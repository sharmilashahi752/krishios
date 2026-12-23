"""A backup is only worth something if it can be brought back."""
import shutil
import sqlite3
import zipfile

import pytest
from django.core.management import CommandError, call_command

from accounts import backup


@pytest.fixture
def place(tmp_path, settings):
    """A small database and uploads folder of our own, never the test database itself."""
    db = tmp_path / "live.sqlite3"
    with sqlite3.connect(db) as c:
        c.execute("create table t (x)")
        c.execute("insert into t values ('before')")
    c.close()
    settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": str(db)}}
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.BACKUP_DIR = tmp_path / "backups"
    (settings.MEDIA_ROOT / "leaf").mkdir(parents=True)
    (settings.MEDIA_ROOT / "leaf" / "a.jpg").write_bytes(b"photo")
    return tmp_path


def value(place):
    c = sqlite3.connect(place / "live.sqlite3")
    try:
        return c.execute("select x from t").fetchall()
    finally:
        c.close()


def change(place):
    c = sqlite3.connect(place / "live.sqlite3")
    c.execute("update t set x = 'after'")
    c.commit()
    c.close()
    (place / "media" / "leaf" / "a.jpg").unlink()


def test_data_and_photos_come_back(place, capsys):
    path, files, _ = backup.create(place / "backups")
    assert files == 1
    change(place)
    call_command("restore_backup", str(path))  # only a check
    assert value(place) == [("after",)] and "--yes" in capsys.readouterr().out
    call_command("restore_backup", str(path), "--yes")
    assert value(place) == [("before",)]
    assert (place / "media" / "leaf" / "a.jpg").read_bytes() == b"photo"
    assert len(list((place / "backups").glob("*.zip"))) == 2  # the replaced data was saved first


def test_damaged_or_foreign_files_change_nothing(place):
    path, *_ = backup.create(place / "backups")
    bad = place / "bad.zip"
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(bad, "w") as b:
        for n in a.namelist():
            b.writestr(n, b"other" if n == "media/leaf/a.jpg" else a.read(n))
    half = place / "half.zip"
    half.write_bytes(path.read_bytes()[:200])
    change(place)
    for f in (bad, half):
        with pytest.raises(CommandError):
            call_command("restore_backup", str(f), "--yes")
    assert value(place) == [("after",)]


def test_a_backup_cannot_write_outside_the_uploads(place):
    import hashlib

    path, *_ = backup.create(place / "backups")
    evil = place / "evil.zip"
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(evil, "w") as b:
        for n in a.namelist():
            if n != backup.SUMS:
                b.writestr(n, a.read(n))
        b.writestr("media/../../x.txt", b"x")
        b.writestr(backup.SUMS, a.read(backup.SUMS).decode() + f"{hashlib.sha256(b'x').hexdigest()}  media/../../x.txt\n")
    with pytest.raises(backup.BackupError, match="outside"):
        backup.restore(evil)
    assert value(place) == [("before",)] and not (place.parent / "x.txt").exists()


def test_only_the_newest_are_kept_and_a_failure_leaves_nothing(place, monkeypatch):
    folder = place / "backups"
    path, *_ = backup.create(folder)
    for n in range(1, 5):
        shutil.copy(path, folder / f"{backup.PREFIX}2020010{n}-000000.zip")
    _, _, removed = backup.create(folder, keep=3)
    left = sorted(p.name for p in folder.glob("*.zip"))
    assert len(left) == 3 and removed >= 2 and path.name in left
    monkeypatch.setattr(backup, "check", lambda p: (_ for _ in ()).throw(backup.BackupError("no")))
    with pytest.raises(CommandError, match="No backup was made"):
        call_command("backup")
    assert sorted(p.name for p in folder.iterdir()) == left
