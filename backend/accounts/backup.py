"""One ZIP with everything needed to bring KrishiOS back: the database and the uploaded files.

SQLite is copied with its own backup function, so it is safe while people work. PostgreSQL is
saved with pg_dump, which must be installed. backend/.env (the secret keys) is left out on
purpose: keep it somewhere else, because this file is meant to be copied to other places.
"""
import hashlib
import os
import sqlite3
import subprocess
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

from django.conf import settings
from django.db import connections
from django.utils import timezone

PREFIX = "krishios-backup-"
SQLITE, POSTGRES, SUMS = "database.sqlite3", "database.dump", "sha256.txt"


class BackupError(Exception):
    pass


def _db():
    return settings.DATABASES["default"]


def _pg(program, *args):
    db = _db()
    command = [str(Path(os.environ.get("PG_BIN", "")) / program), "-h", db["HOST"], "-p", str(db["PORT"]), "-U", db["USER"], *args]
    try:
        r = subprocess.run(command, env={**os.environ, "PGPASSWORD": db["PASSWORD"]}, capture_output=True, text=True)
    except FileNotFoundError:
        raise BackupError(f"{program} was not found. Install the PostgreSQL client, or set PG_BIN to its folder.") from None
    if r.returncode:
        raise BackupError(f"{program}: {r.stderr.strip()[-500:]}")


def _is_sqlite():
    return _db()["ENGINE"].endswith("sqlite3")


def _dump(folder):
    if _is_sqlite():
        target = Path(folder) / SQLITE
        with closing(sqlite3.connect(_db()["NAME"])) as source, closing(sqlite3.connect(target)) as copy:
            source.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("The copied database is damaged.")
        return target
    target = Path(folder) / POSTGRES
    _pg("pg_dump", "-Fc", "--no-owner", "-f", str(target), _db()["NAME"])
    return target


def create(folder, keep=14):
    """Write a new backup into folder, check it, then remove the oldest ones beyond `keep`."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    # Down to the microsecond: the copy made just before a restore must not replace the backup itself.
    final = folder / f"{PREFIX}{timezone.localtime():%Y%m%d-%H%M%S-%f}.zip"
    part = final.with_suffix(".part")  # a backup that stopped halfway never looks like a good one
    media, sums = Path(settings.MEDIA_ROOT), {}
    try:
        with tempfile.TemporaryDirectory(dir=folder) as tmp, zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            files = [(_dump(tmp), None)] + [(f, f"media/{f.relative_to(media).as_posix()}") for f in sorted(media.rglob("*")) if f.is_file()]
            for f, name in files:
                try:
                    data = f.read_bytes()
                except FileNotFoundError:
                    continue  # a photo deleted while we were busy
                name = name or f.name
                sums[name] = hashlib.sha256(data).hexdigest()
                z.writestr(name, data)
            z.writestr(SUMS, "".join(f"{s}  {n}\n" for n, s in sums.items()))
        check(part)
        part.replace(final)
    finally:
        part.unlink(missing_ok=True)
    old = sorted(folder.glob(f"{PREFIX}*.zip"))[:-keep] if keep else []
    for f in old:
        f.unlink()
    return final, len(sums) - 1, len(old)


def check(path):
    """Read the whole backup again and compare every file with its checksum. Returns the names."""
    try:
        with zipfile.ZipFile(path) as z:
            names = {}
            for line in z.read(SUMS).decode().splitlines():
                digest, name = line.split("  ", 1)
                if hashlib.sha256(z.read(name)).hexdigest() != digest:
                    raise BackupError(f"{name} in the backup is damaged.")
                names[name] = digest
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise BackupError(f"This is not a complete KrishiOS backup ({e}).") from None
    if not {SQLITE, POSTGRES} & set(names):
        raise BackupError("There is no database in this backup.")
    return names


def restore(path):
    """Put the database and files back. Files uploaded after the backup stay on the disk, unused."""
    names = check(path)
    wanted = SQLITE if _is_sqlite() else POSTGRES
    if wanted not in names:
        raise BackupError("This backup is from the other kind of database.")
    media = Path(settings.MEDIA_ROOT).resolve()
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
        for name in names:
            if name.startswith("media/") and not (media / name[6:]).resolve().is_relative_to(media):
                raise BackupError(f"{name} would be written outside the uploads folder.")
        z.extract(wanted, tmp)
        connections.close_all()
        if wanted == SQLITE:
            with closing(sqlite3.connect(Path(tmp) / SQLITE)) as source, closing(sqlite3.connect(_db()["NAME"], timeout=20)) as live:
                source.backup(live)
        else:
            _pg("pg_restore", "--clean", "--if-exists", "--no-owner", "--single-transaction", "-d", _db()["NAME"], str(Path(tmp) / POSTGRES))
        for name in names:
            if name.startswith("media/"):
                target = media / name[6:]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
    return len(names) - 1
