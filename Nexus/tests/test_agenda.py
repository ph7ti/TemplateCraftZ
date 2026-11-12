import datetime
import threading

import pytest

import core.agenda as agenda


@pytest.fixture
def isolated_agenda(monkeypatch, tmp_path):
    """Isola os arquivos da agenda em um diretório temporário."""
    monkeypatch.setattr(agenda, "AGENDA_FILE", tmp_path / "agenda.json")
    monkeypatch.setattr(agenda, "LOCK_FILE", tmp_path / "agenda.json.lock")
    return tmp_path


def _dt(days=0, hour=9, minute=0):
    return datetime.datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0) \
        + datetime.timedelta(days=days)


def test_parse_schedule_datetime():
    dt = agenda.parse_schedule_datetime("2026-08-18", "08:45")
    assert dt == datetime.datetime(2026, 8, 18, 8, 45)

    # hora com um dígito também é aceita
    assert agenda.parse_schedule_datetime("2026-08-18", "8:05").hour == 8


def test_parse_schedule_datetime_invalid():
    with pytest.raises(ValueError):
        agenda.parse_schedule_datetime("18-08-2026", "08:45")  # data fora do formato
    with pytest.raises(ValueError):
        agenda.parse_schedule_datetime("2026-08-18", "25:00")  # hora inválida
    with pytest.raises(ValueError):
        agenda.parse_schedule_datetime("2026-08-18", "0800")  # sem ':'
    with pytest.raises(ValueError):
        agenda.parse_schedule_datetime(None, "08:45")


def test_add_and_list_schedules(isolated_agenda):
    a = agenda.add_schedule(_dt(days=1, hour=8, minute=45))
    b = agenda.add_schedule(_dt(days=1, hour=13, minute=0))

    pending = agenda.list_schedules()
    assert len(pending) == 2
    assert [s["status"] for s in pending] == ["pending", "pending"]

    # ordenado por datetime
    assert pending[0]["id"] == a["id"]
    assert pending[1]["id"] == b["id"]


def test_remove_schedule(isolated_agenda):
    a = agenda.add_schedule(_dt(days=1))
    assert agenda.remove_schedule(a["id"]) is True
    assert agenda.list_schedules() == []
    assert agenda.remove_schedule("nao-existe") is False


def test_claim_due_only_past(isolated_agenda):
    future = agenda.add_schedule(_dt(days=1, hour=9))   # futuro
    past = agenda.add_schedule(_dt(days=-1, hour=9))    # passado

    claimed = agenda.claim_due()

    assert [c["id"] for c in claimed] == [past["id"]]

    # apenas o futuro permanece pendente
    pending = agenda.list_schedules()
    assert [s["id"] for s in pending] == [future["id"]]

    # não reivindica novamente
    assert agenda.claim_due() == []


def test_claim_due_marks_fired(isolated_agenda):
    agenda.add_schedule(_dt(days=-1))
    agenda.claim_due()

    all_scheds = agenda.list_schedules(include_fired=True)
    assert all_scheds[0]["status"] == "fired"
    assert "fired_at" in all_scheds[0]


def test_run_worker_fires_due(monkeypatch, isolated_agenda):
    agenda.add_schedule(_dt(days=-1))

    fired = []
    stop = threading.Event()

    def cb(sched):
        fired.append(sched)
        stop.set()

    t = threading.Thread(target=agenda.run_worker, args=(stop, cb), kwargs={"poll_interval": 0.05})
    t.start()
    t.join(timeout=2)

    assert len(fired) == 1


def test_corrupt_file_is_safe(isolated_agenda):
    agenda.AGENDA_FILE.write_text("nao e json", encoding="utf-8")
    assert agenda.list_schedules() == []
    assert agenda.claim_due() == []
