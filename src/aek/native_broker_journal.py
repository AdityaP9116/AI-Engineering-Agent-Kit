"""Model-free one-shot supervisor journal; no subprocess, host, or release API.

The broker must own this storage outside the project and outside every replayable
AEK Store backup. A production deployment must also pin its key and prevent
rollback of this journal itself. This prototype never starts/forwards a worker.
"""
from __future__ import annotations

import os
import secrets
import sqlite3
import stat
from contextlib import contextmanager
from pathlib import Path

from aek import native_dispatch, native_readonly, native_stop_proof, scheduler
from aek.core import Error, identifier
from aek.workspace import digest

NAME = "native-metadata-journal.sqlite3"
MARKER = "native-metadata-journal.bootstrapped"
SLOTS = frozenset({"lead", "specialist-a", "specialist-b"})
_SCHEMA = """
CREATE TABLE identity (schema_version INTEGER PRIMARY KEY CHECK(schema_version=2),
                      broker_sha256 TEXT NOT NULL);
CREATE TABLE admissions (
    generation INTEGER PRIMARY KEY,
    operation_sha256 TEXT UNIQUE NOT NULL, lease_sha256 TEXT UNIQUE NOT NULL,
    scope_sha256 TEXT UNIQUE NOT NULL, binding_sha256 TEXT NOT NULL,
    checkout_sha256 TEXT NOT NULL, graph_epoch_sha256 TEXT NOT NULL,
    worker_id TEXT NOT NULL, executor_slot TEXT NOT NULL,
    spent_ns INTEGER, challenge_sha256 TEXT, challenge_boot_sha256 TEXT,
    challenge_created_ns INTEGER, challenge_expiry_ns INTEGER, tombstone_sha256 TEXT,
    state TEXT NOT NULL CHECK(state IN ('reserved','launch-spent','initialize-spent','retired'))
);
CREATE UNIQUE INDEX active_worker ON admissions(worker_id) WHERE state!='retired';
CREATE UNIQUE INDEX active_slot ON admissions(executor_slot) WHERE state!='retired';
"""


class Journal:
    def __init__(self, directory: Path, project_root: Path, broker_sha256, *, bootstrap=False):
        self.broker_sha256 = scheduler._sha(broker_sha256)
        if directory.is_symlink():
            raise Error("Native broker journal directory must be private and fixed")
        self.directory = directory.resolve(strict=True)
        project = project_root.resolve(strict=True)
        if self.directory == project or self.directory.is_relative_to(project):
            raise Error("Native broker journal must be outside the AEK checkout")
        self.path = self.directory / NAME
        marker = self.directory / MARKER
        mode = self.directory.stat()
        if not stat.S_ISDIR(mode.st_mode) or mode.st_uid != os.getuid() or mode.st_mode & 0o077:
            raise Error("Native broker journal requires a private directory")
        if bootstrap:
            try:
                mfd = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
                with os.fdopen(mfd, "wb") as marker_fd:
                    marker_fd.write(self.broker_sha256.encode("ascii"))
                    marker_fd.flush()
                    os.fsync(marker_fd.fileno())
                dfd = os.open(self.directory, os.O_DIRECTORY | os.O_RDONLY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            except OSError:
                raise Error("Native broker journal bootstrap needs a fresh explicit path") from None
            os.close(fd)
            with self._open(write=True) as conn:
                for part in _SCHEMA.split(";"):
                    if part.strip():
                        conn.execute(part)
                conn.execute("INSERT INTO identity VALUES (2, ?)", (self.broker_sha256,))
        try:
            meta = marker.lstat()
            if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_nlink != 1
                    or meta.st_mode & 0o077 or meta.st_size != 64
                    or marker.read_text(encoding="ascii") != self.broker_sha256):
                raise Error("Native broker journal bootstrap marker or key identity does not match")
        except (OSError, UnicodeError):
            raise Error("Native broker journal bootstrap marker unavailable") from None
        with self._open(write=False) as conn:
            self._identity(conn)

    @contextmanager
    def _open(self, *, write):
        try:
            meta = self.path.lstat()
            if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                    or meta.st_nlink != 1 or meta.st_mode & 0o077):
                raise Error("Native broker journal file is not an owned private database")
            connection = sqlite3.connect(self.path.as_uri() + ("?mode=rw" if write else "?mode=ro"),
                                         uri=True, timeout=5)
        except (OSError, sqlite3.Error):
            raise Error("Native broker journal unavailable; no dispatch authorized") from None
        try:
            connection.execute("PRAGMA trusted_schema=OFF")
            if write:
                connection.execute("PRAGMA synchronous=FULL")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
            connection.commit()
        except sqlite3.Error:
            raise Error("Native broker journal rejected or could not commit the operation") from None
        finally:
            connection.close()

    def _identity(self, conn):
        if conn.execute("SELECT schema_version, broker_sha256 FROM identity").fetchall() != [
            (2, self.broker_sha256)
        ]:
            raise Error("Native broker journal key identity does not match")

    def _binding(self, lease):
        b = lease["binding"]
        manifest = native_dispatch._manifest(b["manifest"])
        if manifest["broker_sha256"] != self.broker_sha256:
            raise Error("Native metadata lease is not addressed to this broker")
        key = scheduler._sha(lease["id"])
        if key != digest([native_dispatch.KIND, b]):
            raise Error("Native metadata lease binding digest did not match")
        intent = b["intent"]
        scheduler._shape(intent, "attempt launch_id worker")
        operation = digest([
            "metadata-operation-v1", identifier(b["project"]), scheduler._sha(b["checkout_sha256"]),
            identifier(b["graph"]), identifier(b["node"]), identifier(intent["worker"]),
            scheduler._bounded(intent["attempt"], 1, scheduler.MAX_RETRIES + 1),
            scheduler._sha(intent["launch_id"]), scheduler._sha(b["approval_sha256"]),
            scheduler._sha(b["source_sha256"]),
        ])
        start = scheduler._bounded(lease["reserved_ns"], 0, 2**63 - 1)
        deadline = scheduler._bounded(lease["deadline_ns"], 1, 2**63 - 1)
        if deadline != start + manifest["deadline_seconds"] * native_readonly.NS_PER_SECOND:
            raise Error("Native broker lease deadline does not match its fixed manifest")
        return operation, key, manifest["scope_sha256"], digest([b, start, deadline])

    @staticmethod
    def _check_active(lease):
        boot, now = native_readonly._clock()
        if (boot != lease["binding"]["boot_sha256"]
                or not lease["reserved_ns"] <= now < lease["deadline_ns"]):
            raise Error("Native broker boot or monotonic deadline cannot be verified")
        return now

    def reserve(self, lease, executor_slot):
        """Allocate one independently selected, fixed supervisor slot, model-free only."""
        if not isinstance(executor_slot, str) or executor_slot not in SLOTS:
            raise Error("Native broker needs an approved fixed executor slot")
        exact = self._binding(lease)
        b = lease["binding"]
        checkout = scheduler._sha(b["checkout_sha256"])
        epoch = digest([b["project"], b["graph"], b["approval_sha256"], b["source_sha256"]])
        worker = identifier(b["intent"]["worker"])
        with self._open(write=True) as conn:
            self._identity(conn)
            same = conn.execute(
                "SELECT operation_sha256,lease_sha256,scope_sha256,binding_sha256,generation,executor_slot "
                "FROM admissions WHERE operation_sha256=?", (exact[0],)
            ).fetchone()
            if same:
                if same[:4] != exact or same[5] != executor_slot:
                    raise Error("Existing broker operation cannot change its lease, scope or boot")
                generation = same[4]
            else:
                self._check_active(lease)
                if conn.execute(
                    "SELECT 1 FROM admissions WHERE checkout_sha256=? AND graph_epoch_sha256!=? AND state!='retired'",
                    (checkout, epoch),
                ).fetchone():
                    raise Error("Original graph still owns broker capacity in this checkout")
                row = conn.execute(
                    "INSERT INTO admissions "
                    "(operation_sha256,lease_sha256,scope_sha256,binding_sha256,checkout_sha256,"
                    "graph_epoch_sha256,worker_id,executor_slot,state) "
                    "VALUES (?,?,?,?,?,?,?,?,'reserved')", (*exact, checkout, epoch, worker, executor_slot),
                )
                generation = row.lastrowid
        return generation

    def spend(self, lease, generation, step):
        """Commit one admission transition before the supervisor's corresponding side effect."""
        exact = self._binding(lease)
        scheduler._bounded(generation, 1, 2**63 - 1)
        transitions = {
            "launch": ("reserved", "launch-spent"),
            "initialize": ("launch-spent", "initialize-spent"),
        }
        if step not in transitions:
            raise Error("Unrecognized model-free broker admission step")
        before, after = transitions[step]
        with self._open(write=True) as conn:
            self._identity(conn)
            now = self._check_active(lease)
            changed = conn.execute(
                "UPDATE admissions SET state=?,spent_ns=coalesce(spent_ns,?) "
                "WHERE operation_sha256=? AND lease_sha256=? "
                "AND scope_sha256=? AND binding_sha256=? AND generation=? AND state=? "
                "AND challenge_sha256 IS NULL",
                (after, now, *exact, generation, before),
            ).rowcount
            if changed != 1:
                raise Error("Broker admission is stale, foreign, out of order or already spent")
        return after

    def _closing(self, conn, lease, generation):
        exact = self._binding(lease)
        scheduler._bounded(generation, 1, 2**63 - 1)
        row = conn.execute(
            "SELECT state,spent_ns,challenge_sha256,challenge_boot_sha256,challenge_created_ns,"
            "challenge_expiry_ns FROM admissions WHERE operation_sha256=? AND lease_sha256=? "
            "AND scope_sha256=? AND binding_sha256=? AND generation=?", (*exact, generation)
        ).fetchone()
        if not row or row[0] not in ("launch-spent", "initialize-spent") or row[1] is None:
            raise Error("No exact spent broker admission available for retirement")
        return exact, row

    @staticmethod
    def _fresh(row, challenge):
        boot, now = native_readonly._clock()
        return row[2] == challenge and row[3] == boot and row[4] <= now < row[5]

    def begin_retirement(self, lease, generation):
        """Pause further journal admission, issue one live scoped proof challenge."""
        with self._open(write=True) as conn:
            self._identity(conn)
            exact, row = self._closing(conn, lease, generation)
            if row[2] and self._fresh(row, row[2]):
                raise Error("A live broker retirement challenge is already pending")
            nonce = secrets.token_hex(32)
            boot, now = native_readonly._clock()
            conn.execute(
                "UPDATE admissions SET challenge_sha256=?,challenge_boot_sha256=?,"
                "challenge_created_ns=?,challenge_expiry_ns=? WHERE lease_sha256=? AND generation=?",
                (nonce, boot, now, now + 8*native_readonly.NS_PER_SECOND, exact[1], generation),
            )
        return nonce

    def retire(self, lease, generation, nonce, public_key_der, receipt, signature_hex):
        """Retire only this generation on fresh signed conclusive scope evidence.

        Never advertise this journal-only transition as physical fencing of a
        production transport; the qualified supervisor must exclude side paths.
        """
        scheduler._sha(nonce)
        with self._open(write=False) as conn:
            self._identity(conn)
            _, before = self._closing(conn, lease, generation)
            if not self._fresh(before, nonce):
                raise Error("Broker retirement challenge is stale")
        signed = native_stop_proof.verify_lookup(lease, nonce, public_key_der, receipt, signature_hex)
        if signed.generation != generation or signed.populated_ns < before[1]:
            raise Error("Signed retirement does not match broker generation or dispatch")
        with self._open(write=True) as conn:
            self._identity(conn)
            exact, now = self._closing(conn, lease, generation)
            if now != before or not self._fresh(now, nonce):
                raise Error("Broker admission changed while verifying retirement")
            boot, moment = native_readonly._clock()
            if (boot != now[3] or not now[4] <= moment < now[5]
                    or (boot == lease["binding"]["boot_sha256"] and signed.empty_ns > moment)):
                raise Error("Signed original-scope retirement is not yet observable on this clock")
            conn.execute(
                "UPDATE admissions SET state='retired',tombstone_sha256=?,challenge_sha256=NULL,"
                "challenge_boot_sha256=NULL,challenge_created_ns=NULL,challenge_expiry_ns=NULL "
                "WHERE lease_sha256=? AND generation=?", (signed.tombstone_sha256, exact[1], generation),
            )
        return signed.tombstone_sha256

    def assert_retired(self, lease, generation, tombstone_sha256):
        """Verify the exact durable terminal record without reopening the broker slot."""
        exact = self._binding(lease)
        scheduler._bounded(generation, 1, 2**63 - 1)
        tombstone = scheduler._sha(tombstone_sha256)
        with self._open(write=False) as conn:
            self._identity(conn)
            saved = conn.execute(
                "SELECT state,tombstone_sha256 FROM admissions WHERE operation_sha256=? "
                "AND lease_sha256=? AND scope_sha256=? AND binding_sha256=? AND generation=?",
                (*exact, generation),
            ).fetchone()
        if saved != ("retired", tombstone):
            raise Error("Broker has not authentically retired this exact generation")
