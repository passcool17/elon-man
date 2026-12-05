# Voice tuning: wake word hit rate and answer speed (2026-12-04)

Measured on the Ubuntu mini PC (16-core CPU, no GPU, EMEET C960 USB mic, quiet room: noise floor RMS 0.0014).
Tools: `core/tools/voice-bench/` (`wake_bench.py gen|run`, `analyze.py`, `stt_bench.py`, `sim_latency.py`).
All wake numbers come from synthetic Piper clips (5 voices, 3 speeds, 4 phrases, 3 volumes, 5 noise types),
NOT from a real person in the room.

## Wake word (hey_jarvis, openWakeWord 0.6 onnx)
Hit rate on 900 "hey Jarvis" trials, and false triggers on 0.7 h of lookalike speech
("Hey Travis", "Hey Harvey", "Jarvis est un nom...", Siri/Alexa phrases) played back to back (a worst case).

| setting | hit all | English voices | French-accent voice | false triggers / h of such speech |
|---|---|---|---|---|
| threshold 0.50 (before) | 80.3 % | 99.4 % | 3.9 % | 9.8 |
| 0.30, VAD 0.5 | 88.7 % | 98.9 % | 47.8 % | 26.5 |
| **0.25, VAD 0.5 (now)** | **90.2 %** | 98.9 % | 55.6 % | 32.1 |
| 0.25, no VAD | 91.8 % | 99.9 % | 59.4 % | 73.9 |
| 0.25, VAD + Speex | 90.1 % | 99.2 % | 53.9 % | 33.5 |

Finding: the stock model almost never fires on a French-sounding "hey Jarvis" at 0.5. Lowering the threshold helps;
the Silero VAD gate halves the false triggers for a small loss. Speex noise suppression adds nothing in a quiet room (left off).
Volume and white/pink noise barely matter; babble noise costs ~8 points.
The real fix for an accent is a custom verifier trained on the owner's own voice (openWakeWord `custom_verifier_models`).

The voice plugin now logs `wake_word` with its score, and `wake_near` for scores between 0.12 and the threshold,
so real misses can be read in `~/.elonman/events.jsonl` and the threshold tuned from them.

## Speed (speech end to first spoken word)
Whisper small int8 spends most of its time encoding a padded 30 s window.
`WHISPER_ENCODER_S=15` + `WHISPER_BEAM=2` pad to 15 s instead: median 1527 -> 601 ms per question, and 6.0 % -> 6.4 % word errors
on the same 72 French TTS clips (564 words; quiet clips 12.3 % -> 13.1 %). Small sample, clean TTS voice: real speech may lose more.
`VOICE_SPEC_S=0.3` starts transcribing after 0.3 s of quiet and throws the result away if he keeps talking.
`WAKE_BEEP=1` plays a 90 ms soft chirp the moment the wake word fires.
Real-time sim of the record+STT path (8 clips): speech end to text ready 2032 ms before, 802 ms after (about 1.2 s saved).
Revert any of this by editing `.env` (WHISPER_ENCODER_S=30, WHISPER_BEAM=1, VOICE_SPEC_S=99, WAKE_BEEP=0, WAKE_THRESHOLD=0.5, WAKE_VAD=0).
