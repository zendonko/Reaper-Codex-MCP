"""Estimate guitar attacks and candidate pitches from a captured PCM16 WAV."""
import json
import sys
import wave


def analyze(path):
    try:
        import numpy as np
    except ImportError as exc:
        raise ValueError("Phrase analysis requires NumPy in the server's Python environment.") from exc

    with wave.open(str(path), "rb") as wav:
        rate = wav.getframerate()
        if wav.getsampwidth() != 2:
            raise ValueError("Expected 16-bit PCM WAV")
        audio = np.frombuffer(wav.readframes(wav.getnframes()), "<i2").reshape(-1, wav.getnchannels())
    if len(audio) < rate // 10:
        return []
    signal = audio[:, np.argmax(np.mean(audio.astype(float)**2, axis=0))]
    hop, size = round(rate * .02), round(rate * .08)
    fft_size = 1 << (size - 1).bit_length()
    window = np.hanning(size)
    padded = np.pad(signal, (size//2, size//2))
    # Limit the spectrum to the range relevant to guitar attacks.
    limit = min(fft_size//2 + 1, round(5000 * fft_size/rate))
    spectra = np.array([abs(np.fft.rfft(padded[i:i+size]*window, n=fft_size))[:limit]
                        for i in range(0, len(signal), hop)])
    level = np.max(spectra, axis=1)
    compressed = np.log1p(spectra / max(float(level.max())*.003, 1))
    flux = np.maximum(0, np.diff(compressed, axis=0, prepend=0)).sum(axis=1)
    gate = max(float(level.max())*.018, 16*size)
    attacks = []
    for i, value in enumerate(flux):
        nearby = flux[max(0,i-12):i+13]
        if (level[i] >= gate and value >= max(1, np.median(nearby)*1.8)
                and value == flux[max(0,i-3):i+4].max()):
            if not attacks or i-attacks[-1] >= 4:
                attacks.append(i)

    midi = np.arange(38, 89)
    frequencies = 440 * 2**((midi-69)/12)
    names = "C C# D Eb E F F# G Ab A Bb B".split()
    events = []
    for j, onset in enumerate(attacks):
        end = attacks[j+1] if j+1 < len(attacks) else len(spectra)
        frame = spectra[min(onset+1,end-1):min(onset+6,end)].mean(axis=0)
        residual = frame.copy()
        pitches = []
        bins = np.arange(len(frame))*rate/fft_size
        for _ in range(3):
            # Require fundamental energy and discount peaks explained by a lower note.
            scores = np.interp(frequencies,bins,residual)
            scores *= 1 + np.interp(frequencies*2,bins,residual)/(frame.max()+1)
            k = int(scores.argmax())
            if scores[k] < .12*frame.max() or int(midi[k]) in pitches:
                break
            pitches.append(int(midi[k]))
            for harmonic in range(1, 9):
                center = frequencies[k]*harmonic
                residual[abs(bins-center) < max(rate/fft_size*1.5,center*.025)] = 0
        if not pitches:
            continue
        events.append({"seconds": round(onset*hop/rate, 2),
                       "candidate_notes": [names[p%12]+str(p//12-1) for p in sorted(pitches)]})
    return events


if __name__ == "__main__":
    print(json.dumps(analyze(sys.argv[1])))
