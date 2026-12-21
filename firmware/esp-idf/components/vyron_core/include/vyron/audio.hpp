#pragma once
/*
 * Hardware-independent embedded audio core for the VYRON-X ESP32-S3 voice app.
 *
 * The I2S/DMA driver lives in the vyron_esp component. This component holds
 * the deterministic logic that can be compiled and tested on a host:
 * format validation, ring buffer, frame chunking, VAD, session states and
 * reconnect policy. Physical capture/playback remains NOT VERIFIED until it
 * is tested on real hardware.
 */
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <string>
#include <vector>

namespace vyron::audio {

struct AudioFormat {
  uint32_t sample_rate_hz = 16000;
  uint8_t channels = 1;
  uint16_t frame_ms = 30;

  bool valid() const;
  std::size_t frameSamples() const;
  bool operator==(const AudioFormat& other) const;
};

struct BoardAudioProfile {
  std::string board_name;
  // All pins default to -1 (not configured). Pin numbers must come from the
  // selected board schematic and Kconfig; the core never invents wiring.
  int mic_i2s_port = -1;
  int mic_bclk_pin = -1;
  int mic_ws_pin = -1;
  int mic_sdin_pin = -1;
  int spk_i2s_port = -1;
  int spk_bclk_pin = -1;
  int spk_ws_pin = -1;
  int spk_dout_pin = -1;
  int codec_i2c_sda = -1;
  int codec_i2c_scl = -1;
  std::string codec_name;
  AudioFormat input;
  AudioFormat output;
  std::size_t dma_buffer_count = 6;
  std::size_t dma_buffer_frames = 240;

  bool configured() const;
  std::string validationError() const;
};

class PcmRingBuffer {
 public:
  explicit PcmRingBuffer(std::size_t capacity);

  bool push(const int16_t* samples, std::size_t count);
  std::size_t pop(int16_t* out, std::size_t capacity);
  void clear();
  std::size_t size() const;
  std::size_t capacity() const;
  uint32_t overflows() const;

 private:
  std::vector<int16_t> storage_;
  std::size_t head_ = 0;
  std::size_t size_ = 0;
  uint32_t overflows_ = 0;
  mutable std::mutex mutex_;
};

std::vector<int16_t> downmixToMono(const int16_t* samples, std::size_t sample_count,
                                   uint8_t channels);

class FrameChunker {
 public:
  explicit FrameChunker(std::size_t frame_samples);

  std::vector<std::vector<int16_t>> push(const int16_t* samples, std::size_t count);
  std::size_t buffered() const;
  void reset();

 private:
  std::size_t frame_samples_;
  std::vector<int16_t> buffer_;
};

class EnergyVad {
 public:
  EnergyVad(uint32_t minimum_rms = 900, uint8_t start_frames = 2,
            uint8_t hangover_frames = 4);

  bool update(const int16_t* samples, std::size_t count);
  bool speaking() const;
  double lastRms() const;
  void reset();

 private:
  double minimum_rms_;
  uint8_t start_frames_;
  uint8_t hangover_frames_;
  uint8_t active_frames_ = 0;
  uint8_t quiet_frames_ = 0;
  bool speaking_ = false;
  double last_rms_ = 0.0;
};

enum class SessionState { Idle, Capturing, Processing, Speaking, Failed, Cancelled };

const char* sessionStateName(SessionState state);

class VoiceSession {
 public:
  bool startCapture();
  bool stopCaptureAndProcess();
  bool startPlayback();
  bool complete();
  void cancel();
  void networkLost();
  void deviceFailed(const std::string& detail = "");
  bool reset();

  SessionState state() const { return state_; }
  const std::string& error() const { return error_; }

 private:
  SessionState state_ = SessionState::Idle;
  std::string error_;
};

class ReconnectPolicy {
 public:
  ReconnectPolicy(uint32_t initial_ms = 1000, uint32_t max_ms = 30000);

  uint32_t nextDelayMs();
  void reset();
  uint32_t currentDelayMs() const { return current_ms_; }

 private:
  uint32_t initial_ms_;
  uint32_t max_ms_;
  uint32_t current_ms_;
};

class AudioTransport {
 public:
  virtual ~AudioTransport() = default;
  virtual bool connect() = 0;
  virtual bool connected() const = 0;
  virtual bool sendAudio(const int16_t* samples, std::size_t count) = 0;
  virtual std::size_t receivePlayback(int16_t* out, std::size_t capacity) = 0;
  virtual void close() = 0;
};

class AudioDevice {
 public:
  virtual ~AudioDevice() = default;
  virtual bool begin(const BoardAudioProfile& profile, std::string& error) = 0;
  virtual bool read(int16_t* out, std::size_t capacity, std::size_t& count) = 0;
  virtual bool write(const int16_t* samples, std::size_t count) = 0;
  virtual void end() = 0;
};

}  // namespace vyron::audio
