#include "vyron/audio.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace vyron::audio {
namespace {

bool isAllowedRate(uint32_t rate) {
  return rate == 8000 || rate == 16000 || rate == 24000 || rate == 32000 || rate == 48000;
}

}  // namespace

bool AudioFormat::valid() const {
  if (!isAllowedRate(sample_rate_hz)) return false;
  if (channels != 1 && channels != 2) return false;
  if (frame_ms < 10 || frame_ms > 60) return false;
  return (sample_rate_hz * frame_ms) % 1000 == 0;
}

std::size_t AudioFormat::frameSamples() const {
  if (!valid()) return 0;
  return static_cast<std::size_t>(sample_rate_hz) * frame_ms / 1000u * channels;
}

bool AudioFormat::operator==(const AudioFormat& other) const {
  return sample_rate_hz == other.sample_rate_hz && channels == other.channels &&
         frame_ms == other.frame_ms;
}

std::string BoardAudioProfile::validationError() const {
  if (mic_i2s_port < 0 || mic_bclk_pin < 0 || mic_ws_pin < 0 || mic_sdin_pin < 0) {
    return "microphone I2S pins are not configured";
  }
  if (spk_i2s_port < 0 || spk_bclk_pin < 0 || spk_ws_pin < 0 || spk_dout_pin < 0) {
    return "speaker I2S pins are not configured";
  }
  if (codec_name.empty()) return "audio codec is not selected";
  if (board_name.empty()) return "board name is not configured";
  if (!input.valid()) return "input audio format is invalid";
  if (!output.valid()) return "output audio format is invalid";
  if (dma_buffer_count == 0 || dma_buffer_count > 32) return "DMA buffer count is invalid";
  if (dma_buffer_frames == 0 || dma_buffer_frames > 4096) return "DMA buffer size is invalid";
  return "";
}

bool BoardAudioProfile::configured() const { return validationError().empty(); }

PcmRingBuffer::PcmRingBuffer(std::size_t capacity) : storage_(capacity, 0) {}

bool PcmRingBuffer::push(const int16_t* samples, std::size_t count) {
  if ((samples == nullptr && count != 0) || count == 0) {
    if (count != 0) {
      std::lock_guard<std::mutex> lock(mutex_);
      if (overflows_ != std::numeric_limits<uint32_t>::max()) ++overflows_;
    }
    return count == 0;
  }
  std::lock_guard<std::mutex> lock(mutex_);
  if (count > storage_.size() - size_) {
    if (overflows_ != std::numeric_limits<uint32_t>::max()) ++overflows_;
    return false;
  }
  for (std::size_t i = 0; i < count; ++i) {
    storage_[(head_ + size_ + i) % storage_.size()] = samples[i];
  }
  size_ += count;
  return true;
}

std::size_t PcmRingBuffer::pop(int16_t* out, std::size_t capacity) {
  if (out == nullptr || capacity == 0) return 0;
  std::lock_guard<std::mutex> lock(mutex_);
  const std::size_t count = std::min(size_, capacity);
  for (std::size_t i = 0; i < count; ++i) {
    out[i] = storage_[(head_ + i) % storage_.size()];
  }
  head_ = (head_ + count) % storage_.size();
  size_ -= count;
  return count;
}

void PcmRingBuffer::clear() {
  std::lock_guard<std::mutex> lock(mutex_);
  head_ = 0;
  size_ = 0;
}

std::size_t PcmRingBuffer::size() const {
  std::lock_guard<std::mutex> lock(mutex_);
  return size_;
}

std::size_t PcmRingBuffer::capacity() const { return storage_.size(); }

uint32_t PcmRingBuffer::overflows() const {
  std::lock_guard<std::mutex> lock(mutex_);
  return overflows_;
}

std::vector<int16_t> downmixToMono(const int16_t* samples, std::size_t sample_count,
                                   uint8_t channels) {
  std::vector<int16_t> mono;
  if (samples == nullptr || channels == 0 || sample_count % channels != 0) return mono;
  if (channels == 1) {
    mono.assign(samples, samples + sample_count);
    return mono;
  }
  if (channels != 2) return mono;
  mono.reserve(sample_count / 2);
  for (std::size_t i = 0; i + 1 < sample_count; i += 2) {
    const int32_t mixed = (static_cast<int32_t>(samples[i]) + samples[i + 1]) / 2;
    mono.push_back(static_cast<int16_t>(mixed));
  }
  return mono;
}

FrameChunker::FrameChunker(std::size_t frame_samples) : frame_samples_(frame_samples) {}

std::vector<std::vector<int16_t>> FrameChunker::push(const int16_t* samples, std::size_t count) {
  std::vector<std::vector<int16_t>> frames;
  if (samples == nullptr || count == 0 || frame_samples_ == 0) return frames;
  buffer_.insert(buffer_.end(), samples, samples + count);
  std::size_t offset = 0;
  while (buffer_.size() - offset >= frame_samples_) {
    frames.emplace_back(buffer_.begin() + static_cast<std::ptrdiff_t>(offset),
                        buffer_.begin() + static_cast<std::ptrdiff_t>(offset + frame_samples_));
    offset += frame_samples_;
  }
  if (offset != 0) {
    buffer_.erase(buffer_.begin(), buffer_.begin() + static_cast<std::ptrdiff_t>(offset));
  }
  return frames;
}

std::size_t FrameChunker::buffered() const { return buffer_.size(); }

void FrameChunker::reset() { buffer_.clear(); }

EnergyVad::EnergyVad(uint32_t minimum_rms, uint8_t start_frames, uint8_t hangover_frames)
    : minimum_rms_(static_cast<double>(minimum_rms)),
      start_frames_(std::max<uint8_t>(start_frames, 1)),
      hangover_frames_(std::max<uint8_t>(hangover_frames, 1)) {}

bool EnergyVad::update(const int16_t* samples, std::size_t count) {
  if (samples == nullptr || count == 0) return speaking_;
  double energy = 0.0;
  for (std::size_t i = 0; i < count; ++i) {
    const double value = static_cast<double>(samples[i]);
    energy += value * value;
  }
  last_rms_ = std::sqrt(energy / static_cast<double>(count));
  if (last_rms_ >= minimum_rms_) {
    quiet_frames_ = 0;
    if (active_frames_ < 255) ++active_frames_;
    if (active_frames_ >= start_frames_) speaking_ = true;
  } else {
    active_frames_ = 0;
    if (speaking_) {
      if (quiet_frames_ < 255) ++quiet_frames_;
      if (quiet_frames_ >= hangover_frames_) speaking_ = false;
    }
  }
  return speaking_;
}

bool EnergyVad::speaking() const { return speaking_; }

double EnergyVad::lastRms() const { return last_rms_; }

void EnergyVad::reset() {
  active_frames_ = 0;
  quiet_frames_ = 0;
  speaking_ = false;
  last_rms_ = 0.0;
}

const char* sessionStateName(SessionState state) {
  switch (state) {
    case SessionState::Idle: return "Idle";
    case SessionState::Capturing: return "Capturing";
    case SessionState::Processing: return "Processing";
    case SessionState::Speaking: return "Speaking";
    case SessionState::Failed: return "Failed";
    case SessionState::Cancelled: return "Cancelled";
  }
  return "Unknown";
}

bool VoiceSession::startCapture() {
  if (state_ == SessionState::Capturing || state_ == SessionState::Processing ||
      state_ == SessionState::Speaking) {
    return false;
  }
  state_ = SessionState::Capturing;
  error_.clear();
  return true;
}

bool VoiceSession::stopCaptureAndProcess() {
  if (state_ != SessionState::Capturing) return false;
  state_ = SessionState::Processing;
  return true;
}

bool VoiceSession::startPlayback() {
  if (state_ != SessionState::Processing) return false;
  state_ = SessionState::Speaking;
  return true;
}

bool VoiceSession::complete() {
  if (state_ != SessionState::Speaking && state_ != SessionState::Processing) return false;
  state_ = SessionState::Idle;
  return true;
}

void VoiceSession::cancel() {
  if (state_ == SessionState::Idle) return;
  state_ = SessionState::Cancelled;
}

void VoiceSession::networkLost() {
  if (state_ == SessionState::Idle) return;
  state_ = SessionState::Failed;
  error_ = "network_unavailable";
}

void VoiceSession::deviceFailed(const std::string& detail) {
  state_ = SessionState::Failed;
  error_ = detail.empty() ? "device_failure" : detail;
}

bool VoiceSession::reset() {
  if (state_ == SessionState::Capturing || state_ == SessionState::Processing ||
      state_ == SessionState::Speaking) {
    return false;
  }
  state_ = SessionState::Idle;
  error_.clear();
  return true;
}

ReconnectPolicy::ReconnectPolicy(uint32_t initial_ms, uint32_t max_ms)
    : initial_ms_(initial_ms == 0 ? 1 : initial_ms),
      max_ms_(std::max(max_ms, initial_ms == 0 ? 1 : initial_ms)),
      current_ms_(initial_ms == 0 ? 1 : initial_ms) {}

uint32_t ReconnectPolicy::nextDelayMs() {
  const uint32_t delay = current_ms_;
  if (current_ms_ >= max_ms_ / 2) {
    current_ms_ = max_ms_;
  } else {
    current_ms_ *= 2;
  }
  return delay;
}

void ReconnectPolicy::reset() { current_ms_ = initial_ms_; }

}  // namespace vyron::audio
