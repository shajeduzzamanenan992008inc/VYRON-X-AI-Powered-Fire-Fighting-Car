#include "AudioSubsystem.h"

namespace vyron {
namespace audio {

bool AudioFormat::valid() const {
  return sampleRateHz > 0 && channels > 0 && frameDurationMs > 0 &&
         (static_cast<uint64_t>(sampleRateHz) * frameDurationMs) % 1000 == 0;
}

size_t AudioFormat::frameSamples() const {
  if (!valid()) {
    return 0;
  }
  return static_cast<size_t>(
      (static_cast<uint64_t>(sampleRateHz) * frameDurationMs) / 1000);
}

bool AudioFormat::matches(const AudioFormat& other) const {
  return valid() && other.valid() && sampleRateHz == other.sampleRateHz &&
         channels == other.channels && frameDurationMs == other.frameDurationMs;
}

Error downmixToMono(const PcmFrame& input, uint32_t outputSampleRateHz,
                    int16_t* output, size_t outputCapacity,
                    size_t& outputSampleCount) {
  outputSampleCount = 0;
  if (!input.samples || !output || input.sampleCount == 0 ||
      input.channels == 0 || input.sampleCount % input.channels != 0 ||
      input.sampleRateHz == 0 || outputSampleRateHz == 0) {
    return Error::InvalidArgument;
  }
  if (input.sampleRateHz != outputSampleRateHz) {
    return Error::SampleRateMismatch;
  }

  const size_t frames = input.sampleCount / input.channels;
  if (frames > outputCapacity) {
    return Error::OutputTooSmall;
  }
  for (size_t frame = 0; frame < frames; ++frame) {
    int32_t sum = 0;
    for (size_t channel = 0; channel < input.channels; ++channel) {
      sum += input.samples[frame * input.channels + channel];
    }
    output[frame] = static_cast<int16_t>(sum / input.channels);
  }
  outputSampleCount = frames;
  return Error::None;
}

EnergyVad::EnergyVad(uint16_t minimumRms, uint8_t startFrames,
                     uint8_t hangoverFrames)
    : minimumMeanSquare_(static_cast<uint64_t>(minimumRms) * minimumRms),
      startFrames_(startFrames == 0 ? 1 : startFrames),
      hangoverFrames_(hangoverFrames == 0 ? 1 : hangoverFrames) {}

bool EnergyVad::update(const int16_t* samples, size_t sampleCount) {
  if (!samples || sampleCount == 0) {
    return speaking_;
  }
  uint64_t sumSquares = 0;
  for (size_t i = 0; i < sampleCount; ++i) {
    const int64_t sample = samples[i];
    sumSquares += static_cast<uint64_t>(sample * sample);
  }
  const bool active = sumSquares / sampleCount >= minimumMeanSquare_;
  if (active) {
    activeFrames_ = activeFrames_ < startFrames_
                        ? static_cast<uint8_t>(activeFrames_ + 1)
                        : activeFrames_;
    quietFrames_ = 0;
    if (activeFrames_ >= startFrames_) {
      speaking_ = true;
    }
  } else {
    activeFrames_ = 0;
    if (speaking_) {
      quietFrames_ = quietFrames_ < hangoverFrames_
                         ? static_cast<uint8_t>(quietFrames_ + 1)
                         : quietFrames_;
      if (quietFrames_ >= hangoverFrames_) {
        speaking_ = false;
      }
    }
  }
  return speaking_;
}

void EnergyVad::reset() {
  activeFrames_ = 0;
  quietFrames_ = 0;
  speaking_ = false;
}

bool EnergyVad::speaking() const {
  return speaking_;
}

bool VoiceSession::start(const Capabilities& capabilities) {
  if (state_ == SessionState::Capturing || state_ == SessionState::Processing ||
      state_ == SessionState::Speaking) {
    return false;
  }
  capabilities_ = capabilities;
  error_ = Error::None;
  if (!capabilities_.microphone) {
    state_ = SessionState::Failed;
    error_ = Error::InputUnavailable;
    return false;
  }
  if (!capabilities_.codec) {
    state_ = SessionState::Failed;
    error_ = Error::CodecUnavailable;
    return false;
  }
  state_ = SessionState::Capturing;
  return true;
}

bool VoiceSession::stopCapture() {
  if (state_ != SessionState::Capturing) {
    return false;
  }
  state_ = SessionState::Processing;
  return true;
}

bool VoiceSession::startPlayback() {
  if (state_ != SessionState::Processing) {
    return false;
  }
  if (!capabilities_.speaker) {
    state_ = SessionState::Failed;
    error_ = Error::OutputUnavailable;
    return false;
  }
  state_ = SessionState::Speaking;
  return true;
}

bool VoiceSession::complete() {
  if (state_ != SessionState::Processing && state_ != SessionState::Speaking) {
    return false;
  }
  state_ = SessionState::Idle;
  error_ = Error::None;
  return true;
}

void VoiceSession::cancel() {
  if (state_ == SessionState::Capturing || state_ == SessionState::Processing ||
      state_ == SessionState::Speaking) {
    state_ = SessionState::Cancelled;
    error_ = Error::Cancelled;
  }
}

void VoiceSession::networkLost() {
  if (state_ == SessionState::Capturing || state_ == SessionState::Processing ||
      state_ == SessionState::Speaking) {
    state_ = SessionState::Failed;
    error_ = Error::NetworkUnavailable;
  }
}

void VoiceSession::deviceFailed(Error error) {
  if (state_ == SessionState::Capturing || state_ == SessionState::Processing ||
      state_ == SessionState::Speaking) {
    state_ = SessionState::Failed;
    error_ = error == Error::None ? Error::DeviceFailure : error;
  }
}

SessionState VoiceSession::state() const {
  return state_;
}

Error VoiceSession::error() const {
  return error_;
}

}  // namespace audio
}  // namespace vyron
