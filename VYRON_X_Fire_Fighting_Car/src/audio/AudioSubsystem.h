#ifndef VYRON_AUDIO_SUBSYSTEM_H
#define VYRON_AUDIO_SUBSYSTEM_H

#include <array>
#include <cstddef>
#include <cstdint>

namespace vyron {
namespace audio {

struct AudioFormat {
  uint32_t sampleRateHz;
  uint8_t channels;
  uint16_t frameDurationMs;

  bool valid() const;
  size_t frameSamples() const;
  bool matches(const AudioFormat& other) const;
};

struct Capabilities {
  bool microphone = false;
  bool speaker = false;
  bool codec = false;
  bool vad = false;
  bool wakeWord = false;
  bool opus = false;
};

enum class Error {
  None,
  InvalidFormat,
  InvalidArgument,
  SampleRateMismatch,
  OutputTooSmall,
  BufferFull,
  InputUnavailable,
  OutputUnavailable,
  CodecUnavailable,
  DeviceFailure,
  NetworkUnavailable,
  Cancelled
};

struct PcmFrame {
  const int16_t* samples;
  size_t sampleCount;
  uint32_t sampleRateHz;
  uint8_t channels;
};

Error downmixToMono(const PcmFrame& input, uint32_t outputSampleRateHz,
                    int16_t* output, size_t outputCapacity,
                    size_t& outputSampleCount);

template <size_t Capacity>
class PcmRingBuffer {
  static_assert(Capacity > 0, "PCM ring buffer capacity must be positive");

 public:
  bool push(const int16_t* samples, size_t count) {
    if ((!samples && count != 0) || count > Capacity - size_) {
      if (overflowCount_ != UINT32_MAX) {
        ++overflowCount_;
      }
      return false;
    }
    for (size_t i = 0; i < count; ++i) {
      storage_[(head_ + size_ + i) % Capacity] = samples[i];
    }
    size_ += count;
    return true;
  }

  bool pop(int16_t* output, size_t capacity, size_t& outputCount) {
    outputCount = 0;
    if (!output || capacity == 0 || size_ == 0) {
      return false;
    }
    outputCount = size_ < capacity ? size_ : capacity;
    for (size_t i = 0; i < outputCount; ++i) {
      output[i] = storage_[(head_ + i) % Capacity];
    }
    head_ = (head_ + outputCount) % Capacity;
    size_ -= outputCount;
    return true;
  }

  void clear() {
    head_ = 0;
    size_ = 0;
  }

  size_t size() const { return size_; }
  static constexpr size_t capacity() { return Capacity; }
  uint32_t overflowCount() const { return overflowCount_; }

 private:
  std::array<int16_t, Capacity> storage_{};
  size_t head_ = 0;
  size_t size_ = 0;
  uint32_t overflowCount_ = 0;
};

class EnergyVad {
 public:
  explicit EnergyVad(uint16_t minimumRms = 900,
                     uint8_t startFrames = 2,
                     uint8_t hangoverFrames = 4);

  bool update(const int16_t* samples, size_t sampleCount);
  void reset();
  bool speaking() const;

 private:
  uint64_t minimumMeanSquare_;
  uint8_t startFrames_;
  uint8_t hangoverFrames_;
  uint8_t activeFrames_ = 0;
  uint8_t quietFrames_ = 0;
  bool speaking_ = false;
};

enum class SessionState {
  Idle,
  Capturing,
  Processing,
  Speaking,
  Cancelled,
  Failed
};

class VoiceSession {
 public:
  bool start(const Capabilities& capabilities);
  bool stopCapture();
  bool startPlayback();
  bool complete();
  void cancel();
  void networkLost();
  void deviceFailed(Error error);

  SessionState state() const;
  Error error() const;

 private:
  Capabilities capabilities_{};
  SessionState state_ = SessionState::Idle;
  Error error_ = Error::None;
};

class AudioDevice {
 public:
  virtual ~AudioDevice() = default;
  virtual Capabilities capabilities() const = 0;
  virtual Error begin(const AudioFormat& input, const AudioFormat& output) = 0;
  virtual Error capture(int16_t* output, size_t capacity,
                        size_t& sampleCount) = 0;
  virtual Error playback(const int16_t* samples, size_t sampleCount) = 0;
  virtual void shutdown() = 0;
};

}  // namespace audio
}  // namespace vyron

#endif
