# AI Voice Audio Path — Design Notes

Status: design note only. No component values or differential pins are guessed.
The host-tested `src/audio/AudioSubsystem` is not wired into firmware and does
not implement this path. A verified build requires the exact SIM800L hardware
manual, identified audio codec/microphone/speaker and their datasheets. Do not
wire from this document alone.

## Roles

- SIM800L: cellular voice connection only (AT UART is not audio).
- Voice gateway: separate device with Wi-Fi/broadband, audio codec, mic, speaker.
- Primary controller (ESP32-S3 preferred): runs firmware + maybe gateway if resources allow.

## Required audio path

SIM800L MIC+/MIC- and SPK+/SPK- -> audio front-end/codec -> gateway -> Internet -> AI backend -> gateway -> codec -> SIM800L SPK.

## Constraints

- SIM800L MIC input is analog; needs bias and level matching per its datasheet.
- Speaker output needs an amplifier rated for the speaker impedance.
- Echo cancellation and noise suppression are mandatory for usable calls.
- Grounding and isolation must follow the SIM800L hardware guide.
- SIM800L GPRS data is not sufficient for real-time AI speech; use independent broadband.

## Fallback modes (must be clearly labelled)

1. Real-time cloud AI conversation (requires audio + Internet).
2. Local prerecorded voice announcement (requires playback hardware).
3. SMS notification (available where GSM works).
4. Basic GSM call without AI audio.

Never represent mode 2/3/4 as mode 1.

## Current VYRON-X status

The ESP32-S3 microphone/codec hardware and pinout have not been identified.
There is no physical I2S driver, DMA audio task, wake-word model, Opus encoder/
decoder, or audio transport in this repository. The PCM/VAD/session code is a
host-testable abstraction only. Dashboard browser transcription/speech output
is a separate service and is not a SIM800L call-audio path.
