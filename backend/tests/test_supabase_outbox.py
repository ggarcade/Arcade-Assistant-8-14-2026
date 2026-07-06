import json

from backend.services.supabase_client import SupabaseClient


class FakeInsert:
    def __init__(self, row, should_fail):
        self.row = row
        self.should_fail = should_fail

    def execute(self):
        if self.should_fail(self.row):
            raise RuntimeError(f"upload rejected for {self.row.get('game_id', 'unknown')}")
        return object()


class FakeScoreTable:
    def __init__(self, should_fail):
        self.should_fail = should_fail
        self.inserted = []

    def insert(self, row):
        self.inserted.append(row)
        return FakeInsert(row, self.should_fail)


class FakeSupabase:
    def __init__(self, should_fail):
        self.score_table = FakeScoreTable(should_fail)

    def table(self, name):
        assert name == "cabinet_game_score"
        return self.score_table


def _client_with_outbox(tmp_path, monkeypatch, rows):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    client = SupabaseClient(url="https://example.supabase.co", anon_key="anon")
    scores_path = client._outbox_dir / "scores.jsonl"
    scores_path.parent.mkdir(parents=True, exist_ok=True)
    scores_path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )
    return client, scores_path


def _read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_flush_outbox_keeps_all_score_rows_when_uploads_fail(tmp_path, monkeypatch, caplog):
    rows = [
        {"game_id": "pacman", "game_title": "Pac-Man", "score": 1200, "timestamp": "2026-06-09T10:00:00Z"},
        {"game_id": "galaga", "game_title": "Galaga", "score": 900, "timestamp": "2026-06-09T10:05:00Z"},
    ]
    client, scores_path = _client_with_outbox(tmp_path, monkeypatch, rows)
    fake = FakeSupabase(lambda _row: True)
    monkeypatch.setattr(client, "_get_client", lambda admin=False: fake)

    client.flush_outbox()

    assert _read_jsonl(scores_path) == rows
    assert [row["game_id"] for row in fake.score_table.inserted] == ["pacman", "galaga"]
    assert "Failed to flush score outbox row" in caplog.text
    assert "Score outbox flush kept 2 failed row(s) for retry" in caplog.text


def test_flush_outbox_removes_score_file_when_all_rows_succeed(tmp_path, monkeypatch):
    rows = [
        {"game_id": "pacman", "game_title": "Pac-Man", "score": 1200, "timestamp": "2026-06-09T10:00:00Z"},
        {"game_id": "galaga", "game_title": "Galaga", "score": 900, "timestamp": "2026-06-09T10:05:00Z"},
    ]
    client, scores_path = _client_with_outbox(tmp_path, monkeypatch, rows)
    fake = FakeSupabase(lambda _row: False)
    monkeypatch.setattr(client, "_get_client", lambda admin=False: fake)

    client.flush_outbox()

    assert not scores_path.exists()
    assert [row["game_id"] for row in fake.score_table.inserted] == ["pacman", "galaga"]


def test_flush_outbox_retains_only_failed_score_rows(tmp_path, monkeypatch):
    rows = [
        {"game_id": "pacman", "game_title": "Pac-Man", "score": 1200, "timestamp": "2026-06-09T10:00:00Z"},
        {"game_id": "galaga", "game_title": "Galaga", "score": 900, "timestamp": "2026-06-09T10:05:00Z"},
        {"game_id": "dkong", "game_title": "Donkey Kong", "score": 500, "timestamp": "2026-06-09T10:10:00Z"},
    ]
    client, scores_path = _client_with_outbox(tmp_path, monkeypatch, rows)
    fake = FakeSupabase(lambda row: row["game_id"] == "galaga")
    monkeypatch.setattr(client, "_get_client", lambda admin=False: fake)

    client.flush_outbox()

    assert _read_jsonl(scores_path) == [rows[1]]
    assert [row["game_id"] for row in fake.score_table.inserted] == ["pacman", "galaga", "dkong"]


def test_flush_outbox_discards_malformed_score_line_without_retrying_it(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    client = SupabaseClient(url="https://example.supabase.co", anon_key="anon")
    scores_path = client._outbox_dir / "scores.jsonl"
    scores_path.parent.mkdir(parents=True, exist_ok=True)
    good_row = {"game_id": "pacman", "game_title": "Pac-Man", "score": 1200, "timestamp": "2026-06-09T10:00:00Z"}
    scores_path.write_text("{not-json}\n" + json.dumps(good_row) + "\n", encoding="utf-8")
    fake = FakeSupabase(lambda _row: False)
    monkeypatch.setattr(client, "_get_client", lambda admin=False: fake)

    client.flush_outbox()

    assert not scores_path.exists()
    assert fake.score_table.inserted == [good_row]
    assert "Discarding malformed score outbox line" in caplog.text
