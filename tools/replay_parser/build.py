"""Build the replay parser: fetch pinned jars from Maven Central, then compile.

    python tools/replay_parser/build.py

Needs Java 21 or newer (Clarity 5.2 is built for Java 21). Each jar is checked against
its SHA-256 below before use. Output: tools/replay_parser/build/classes and lib/.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
LIB = HERE / "lib"
CLASSES = HERE / "build" / "classes"
SOURCES = HERE / "src"
MAVEN = "https://repo1.maven.org/maven2"
MIN_JAVA = 21
# (Maven Central path, SHA-256). Checked before every build.
JARS = (
    (
        "com/skadistats/clarity/5.2.1/clarity-5.2.1.jar",
        "99ef1e87ac5c2c73c799ef3d63043b647a69514e743f6de5ec58d13de0616bcf",
    ),
    (
        "com/skadistats/clarity-protobuf/7.2/clarity-protobuf-7.2.jar",
        "1ca2191a9df2e4dc68135eb01e6fd915de770b110479d8e015b6a808a9d42c1a",
    ),
    (
        "it/unimi/dsi/fastutil-core/8.5.12/fastutil-core-8.5.12.jar",
        "f31c20f5b06312f3d5e06e6160a32e274d819aa6cebf27528b26b6b5c0c1df19",
    ),
    (
        "org/xerial/snappy/snappy-java/1.1.10.7/snappy-java-1.1.10.7.jar",
        "4c766cb3f855415ee734b2392949a0b6f12a60879334a74518deaf6270d32e36",
    ),
    (
        "org/slf4j/slf4j-api/2.0.17/slf4j-api-2.0.17.jar",
        "7b751d952061954d5abfed7181c1f645d336091b679891591d63329c622eb832",
    ),
    (
        "org/slf4j/slf4j-nop/2.0.17/slf4j-nop-2.0.17.jar",
        "3716f83649ec66161a2edefd4f49df34d1dd1c51cdcf941996c6987260f0a829",
    ),
)


def java_tool(name: str) -> str:
    """javac or java from JAVA_HOME when set, else from PATH."""
    home = os.environ.get("JAVA_HOME")
    if home:
        for candidate in (Path(home) / "bin" / f"{name}.exe", Path(home) / "bin" / name):
            if candidate.is_file():
                return str(candidate)
    found = shutil.which(name)
    if not found:
        raise SystemExit(
            f"{name} not found. Install Java {MIN_JAVA}+ (for example "
            "'winget install Microsoft.OpenJDK.21') or set JAVA_HOME."
        )
    return found


def java_version(tool: str) -> int:
    out = subprocess.run([tool, "-version"], capture_output=True, text=True)  # noqa: S603
    # "javac 21.0.1" or 'openjdk version "21.0.1"'
    match = re.search(r'(?:version "|javac )(\d+)', out.stderr + out.stdout)
    return int(match.group(1)) if match else 0


def classpath() -> str:
    jars = [str(LIB / Path(path).name) for path, _ in JARS]
    return os.pathsep.join([str(CLASSES), *jars])


def fetch_jars() -> None:
    LIB.mkdir(parents=True, exist_ok=True)
    for path, digest in JARS:
        target = LIB / Path(path).name
        if not target.is_file():
            print(f"Downloading {target.name}")
            url = f"{MAVEN}/{path}"
            request = Request(url, headers={"User-Agent": "dota-coach-build"})  # noqa: S310
            with urlopen(request, timeout=120) as reply:  # noqa: S310 - fixed Maven URL
                target.write_bytes(reply.read())
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != digest:
            target.unlink()
            raise SystemExit(f"{target.name}: checksum mismatch, deleted. Try again.")


def compile_sources() -> None:
    javac = java_tool("javac")
    version = java_version(javac)
    if version < MIN_JAVA:
        raise SystemExit(f"Java {version} found; the parser needs Java {MIN_JAVA} or newer.")
    if CLASSES.exists():
        shutil.rmtree(CLASSES)
    CLASSES.mkdir(parents=True)
    sources = [str(p) for p in SOURCES.rglob("*.java")]
    jars = os.pathsep.join(str(LIB / Path(path).name) for path, _ in JARS)
    subprocess.run(  # noqa: S603 - fixed arguments: our javac, our sources
        [javac, "-proc:none", "-encoding", "UTF-8", "-cp", jars, "-d", str(CLASSES), *sources],
        check=True,
    )


def main() -> int:
    fetch_jars()
    compile_sources()
    print(f"Replay parser built in {CLASSES.relative_to(HERE.parents[1])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
