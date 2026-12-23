from rainy75v2_monitor.pet_state import evaluate_pet_mood
from rainy75v2_monitor.protocol import encode_cover_indexed_6bit
from rainy75v2_monitor.renderer import SCREEN_H, SCREEN_W, render_frame, render_pet_cover
from rainy75v2_monitor.snapshot import SystemSnapshot


def test_render_frame_all_moods_and_missing_fields():
    empty = SystemSnapshot(source="none")
    pet = evaluate_pet_mood(empty)
    img = render_frame(empty, pet)
    assert img.size == (SCREEN_W, SCREEN_H)

    for load, temp in [(5, 40), (35, 55), (70, 74), (95, 90)]:
        snap = SystemSnapshot(cpu_pct=load, cpu_temp_c=temp, gpu_pct=load, source="demo")
        p = evaluate_pet_mood(snap)
        frame = render_frame(snap, p)
        assert frame.size == (320, 172)
        cover = render_pet_cover(p, size=48)
        assert len(encode_cover_indexed_6bit(cover, size=48)) == 1856
