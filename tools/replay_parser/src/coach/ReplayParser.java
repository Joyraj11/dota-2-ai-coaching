package coach;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;

import skadistats.clarity.event.Insert;
import skadistats.clarity.model.CombatLogEntry;
import skadistats.clarity.model.Entity;
import skadistats.clarity.processor.entities.Entities;
import skadistats.clarity.processor.entities.UsesEntities;
import skadistats.clarity.processor.gameevents.OnCombatLogEntry;
import skadistats.clarity.processor.reader.OnTickEnd;
import skadistats.clarity.processor.runner.Context;
import skadistats.clarity.processor.runner.SimpleRunner;
import skadistats.clarity.source.MappedFileSource;

/**
 * Reads a Dota 2 replay (.dem) and writes the facts the post-game review needs, one JSON
 * object per line:
 *
 *   meta   game start time, so every "t" below is the match clock in seconds
 *   dmg    hero-to-hero damage, with the target's health after it and team visibility
 *   mod    a modifier added to a hero by a hero (disables, Black King Bar)
 *   abil   an ability a hero used
 *   item   an item a hero used
 *   death  a hero death, with team visibility
 *   snap   once a second: every real hero's team, position, health and life state
 *
 * Replay-only data. It feeds core/review and never the live coach.
 */
@UsesEntities
public class ReplayParser {
    private static final int INVALID_HANDLE = 16777215;
    private static final float SNAP_EVERY = 1.0f;

    @Insert private Context ctx;
    @Insert private Entities entities;

    private final BufferedWriter out;
    private Float gameStart = null;
    private float lastSnap = -9999f;
    private Float rawOffset = null;  // combat log raw time minus tick time
    private Entity rules = null;

    public ReplayParser(BufferedWriter out) {
        this.out = out;
    }

    private Float clock(CombatLogEntry e) {
        return gameStart == null ? null : e.getTimestamp() - gameStart;
    }

    private static String q(String s) {
        if (s == null) return "null";
        StringBuilder b = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            if (c == '"' || c == '\\') b.append('\\');
            if (c >= 32) b.append(c);
        }
        return b.append('"').toString();
    }

    private static String num(float v) {
        return String.format(Locale.ROOT, "%.2f", v);
    }

    private void write(String line) {
        try {
            out.write(line);
            out.newLine();
        } catch (IOException ex) {
            throw new RuntimeException(ex);
        }
    }

    private float secondsPerTick() {
        return ctx.getMillisPerTick() / 1000f;
    }

    @OnCombatLogEntry
    public void onEntry(CombatLogEntry e) {
        if (rawOffset == null && e.hasTimestampRaw()) {
            rawOffset = e.getTimestampRaw() - ctx.getTick() * secondsPerTick();
        }
        if (gameStart == null) return;  // pre-game setup only
        Float t = clock(e);
        String vis = ",\"vr\":" + e.isVisibleRadiant() + ",\"vd\":" + e.isVisibleDire();
        switch (e.getType()) {
            case DOTA_COMBATLOG_DAMAGE:
                if (e.isAttackerHero() && !e.isAttackerIllusion() && e.isTargetHero()
                        && !e.isTargetIllusion()) {
                    write("{\"k\":\"dmg\",\"t\":" + num(t) + ",\"a\":" + q(e.getAttackerName())
                            + ",\"tg\":" + q(e.getTargetName()) + ",\"v\":" + e.getValue()
                            + ",\"hp\":" + e.getHealth() + ",\"src\":" + q(e.getInflictorName())
                            + vis + "}");
                }
                break;
            case DOTA_COMBATLOG_MODIFIER_ADD:
                // Only modifiers a hero put on a hero: disables, and the hero's own buffs.
                if (e.isTargetHero() && !e.isTargetIllusion() && e.getAttackerName() != null
                        && e.getAttackerName().startsWith("npc_dota_hero_")) {
                    write("{\"k\":\"mod\",\"t\":" + num(t) + ",\"a\":" + q(e.getAttackerName())
                            + ",\"tg\":" + q(e.getTargetName()) + ",\"m\":" + q(e.getInflictorName())
                            + ",\"stun\":" + num(e.hasStunDuration() ? e.getStunDuration() : 0f)
                            + ",\"dur\":" + num(e.hasModifierDuration() ? e.getModifierDuration() : 0f)
                            + vis + "}");
                }
                break;
            case DOTA_COMBATLOG_ABILITY:
                if (e.isAttackerHero() && !e.isAttackerIllusion()) {
                    write("{\"k\":\"abil\",\"t\":" + num(t) + ",\"a\":" + q(e.getAttackerName())
                            + ",\"n\":" + q(e.getInflictorName()) + ",\"tg\":" + q(e.getTargetName())
                            + vis + "}");
                }
                break;
            case DOTA_COMBATLOG_ITEM:
                if (e.isAttackerHero() && !e.isAttackerIllusion()) {
                    write("{\"k\":\"item\",\"t\":" + num(t) + ",\"a\":" + q(e.getAttackerName())
                            + ",\"n\":" + q(e.getInflictorName()) + vis + "}");
                }
                break;
            case DOTA_COMBATLOG_DEATH:
                if (e.isTargetHero() && !e.isTargetIllusion()) {
                    write("{\"k\":\"death\",\"t\":" + num(t) + ",\"a\":" + q(e.getAttackerName())
                            + ",\"tg\":" + q(e.getTargetName()) + vis + "}");
                }
                break;
            default:
                break;
        }
    }

    @OnTickEnd
    public void onTickEnd(boolean synthetic) {
        if (rules == null) {
            rules = entities.stream().filter(Entities.byDtName("CDOTAGamerulesProxy"))
                    .findFirst().orElse(null);
            if (rules == null) return;
        }
        if (gameStart == null) {
            Float start = rules.getProperty("m_pGameRules.m_flGameStartTime");
            if (start == null || start <= 0f) return;
            gameStart = start;
            write("{\"k\":\"meta\",\"game_start\":" + num(gameStart) + ",\"build\":"
                    + ctx.getBuildNumber() + "}");
        }
        if (rawOffset == null) return;
        Integer pausedTicks = rules.getProperty("m_pGameRules.m_nTotalPausedTicks");
        int paused = pausedTicks == null ? 0 : pausedTicks;
        // Same clock as the combat log: raw time, minus pauses, minus the game start.
        float now = (ctx.getTick() - paused) * secondsPerTick() + rawOffset - gameStart;
        if (now - lastSnap < SNAP_EVERY) return;
        lastSnap = now;
        StringBuilder row = new StringBuilder("{\"k\":\"snap\",\"t\":" + num(now) + ",\"h\":[");
        boolean first = true;
        for (Entity hero : (Iterable<Entity>) entities.stream()
                .filter(x -> x.getDtClass().getDtName().startsWith("CDOTA_Unit_Hero_"))::iterator) {
            Integer replica = hero.getProperty("m_hReplicatingOtherHeroModel");
            if (replica != null && replica != INVALID_HANDLE) continue;  // illusion
            Integer cellX = hero.getProperty("CBodyComponent.m_cellX");
            Integer cellY = hero.getProperty("CBodyComponent.m_cellY");
            Float vecX = hero.getProperty("CBodyComponent.m_vecX");
            Float vecY = hero.getProperty("CBodyComponent.m_vecY");
            if (cellX == null || cellY == null || vecX == null || vecY == null) continue;
            float x = cellX * 128f + vecX - 16384f;
            float y = cellY * 128f + vecY - 16384f;
            Integer hp = hero.getProperty("m_iHealth");
            Integer maxHp = hero.getProperty("m_iMaxHealth");
            Integer life = hero.getProperty("m_lifeState");
            Integer team = hero.getProperty("m_iTeamNum");
            if (!first) row.append(',');
            first = false;
            row.append('[').append(q(hero.getDtClass().getDtName().substring(16))).append(',')
                    .append(team).append(',').append(Math.round(x)).append(',')
                    .append(Math.round(y)).append(',').append(hp).append(',').append(maxHp)
                    .append(',').append(life == null ? -1 : life).append(']');
        }
        row.append("]}");
        write(row.toString());
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 2) {
            System.err.println("usage: ReplayParser <replay.dem> <out.jsonl>");
            System.exit(2);
        }
        try (BufferedWriter out = Files.newBufferedWriter(Path.of(args[1]), StandardCharsets.UTF_8)) {
            new SimpleRunner(new MappedFileSource(args[0])).runWith(new ReplayParser(out));
        }
    }
}
