#pragma once
#include <string>

#include "vyron/audio.hpp"

namespace vyron::esp {

// ESP-IDF I2S standard-mode implementation of the audio device interface.
// Pin numbers come only from BoardAudioProfile (Kconfig); none are invented.
// Physical capture/playback is NOT VERIFIED until tested on real hardware.
class I2sAudioDevice : public vyron::audio::AudioDevice {
 public:
  bool begin(const vyron::audio::BoardAudioProfile& profile, std::string& error) override;
  bool read(int16_t* out, std::size_t capacity, std::size_t& count) override;
  bool write(const int16_t* samples, std::size_t count) override;
  void end() override;

 private:
  void* mic_handle_ = nullptr;
  void* spk_handle_ = nullptr;
  bool started_ = false;
};

}  // namespace vyron::esp
