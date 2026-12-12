import numpy as np

from voice.audio import SAMPLE_RATE, Segmenter, pcm16_to_float


def tone(seconds: float, amp: float = 0.2, freq: float = 220.0) -> np.ndarray:
    t = np.arange(int(SAMPLE_RATE * seconds)) / SAMPLE_RATE
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def silence(seconds: float, amp: float = 0.001) -> np.ndarray:
    rng = np.random.default_rng(0)
    return (amp * rng.standard_normal(int(SAMPLE_RATE * seconds))).astype(np.float32)


def feed_chunked(seg: Segmenter, audio: np.ndarray, chunk: int = 1600) -> list[np.ndarray]:
    out = []
    for i in range(0, len(audio), chunk):
        out += seg.feed(audio[i : i + chunk])
    return out


def test_pcm16_roundtrip():
    data = np.array([0, 16384, -32768, 32767], dtype="<i2").tobytes()
    f = pcm16_to_float(data)
    assert f.dtype == np.float32
    assert np.allclose(f, [0, 0.5, -1, 32767 / 32768])


def test_two_sentences_give_two_segments():
    seg = Segmenter(silence_ms=600)
    audio = np.concatenate([silence(1), tone(1.5), silence(1), tone(0.8), silence(1)])
    out = feed_chunked(seg, audio)
    assert len(out) == 2
    assert 1.4 < len(out[0]) / SAMPLE_RATE < 2.2  # speech + pre-roll + short tail
    assert not seg.active


def test_short_click_is_ignored():
    seg = Segmenter(min_speech_ms=250)
    out = feed_chunked(seg, np.concatenate([silence(1), tone(0.06), silence(1)]))
    assert out == []


def test_flush_ends_running_utterance():
    seg = Segmenter()
    assert feed_chunked(seg, np.concatenate([silence(0.5), tone(1.0)])) == []
    assert seg.active
    assert len(seg.current()) > SAMPLE_RATE * 0.9
    out = seg.flush()
    assert out is not None and len(out) > SAMPLE_RATE * 0.9
    assert not seg.active


def test_long_speech_is_cut():
    seg = Segmenter(max_segment_s=4)
    out = feed_chunked(seg, np.concatenate([silence(0.5), tone(10), silence(1)]))
    assert len(out) >= 3
    assert all(len(o) / SAMPLE_RATE <= 4.5 for o in out)


def test_adapts_to_background_noise():
    seg = Segmenter()
    noisy = silence(3, amp=0.01)  # louder room, no speech
    assert feed_chunked(seg, noisy) == []
    assert not seg.active
    out = feed_chunked(seg, np.concatenate([tone(1.0, amp=0.3) + silence(1, 0.01), silence(1, 0.01)]))
    assert len(out) == 1
