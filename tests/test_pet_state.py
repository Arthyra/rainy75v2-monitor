from rainy75v2_monitor.pet_state import evaluate_pet_mood
from rainy75v2_monitor.snapshot import SystemSnapshot


def test_mood_thresholds():
    assert evaluate_pet_mood(SystemSnapshot(cpu_pct=5, gpu_pct=2)).mood == "idle"
    assert evaluate_pet_mood(SystemSnapshot(cpu_pct=30)).mood == "focus"
    assert evaluate_pet_mood(SystemSnapshot(cpu_pct=60)).mood == "busy"
    assert evaluate_pet_mood(SystemSnapshot(cpu_pct=10, cpu_temp_c=88)).mood == "hot"


def test_hysteresis_prevents_flicker():
    # Just below 85C after being hot -> should stay hot with default hysteresis=4
    s = evaluate_pet_mood(SystemSnapshot(cpu_pct=40, cpu_temp_c=82), previous_mood="hot")
    assert s.mood == "hot"
    # Clearly cooled down -> transitions down
    s2 = evaluate_pet_mood(SystemSnapshot(cpu_pct=40, cpu_temp_c=75), previous_mood="hot")
    assert s2.mood == "busy"
