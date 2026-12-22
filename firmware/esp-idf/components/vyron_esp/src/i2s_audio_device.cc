#include "vyron_esp/i2s_audio_device.hpp"

#if defined(ESP_PLATFORM) && __has_include(<driver/i2s_std.h>)
#include <driver/i2s_std.h>

namespace vyron::esp {

bool I2sAudioDevice::begin(const vyron::audio::BoardAudioProfile& profile, std::string& error) {
  if (started_) return true;
  const std::string validation = profile.validationError();
  if (!validation.empty()) {
    error = validation;
    return false;
  }
  if (profile.mic_i2s_port == profile.spk_i2s_port) {
    error = "microphone and speaker must use different I2S ports";
    return false;
  }
  i2s_chan_config_t mic_cfg =
      I2S_CHANNEL_DEFAULT_CONFIG(static_cast<i2s_port_t>(profile.mic_i2s_port), I2S_ROLE_MASTER);
  mic_cfg.dma_desc_num = profile.dma_buffer_count;
  mic_cfg.dma_frame_num = profile.dma_buffer_frames;
  i2s_chan_handle_t mic = nullptr;
  if (i2s_new_channel(&mic_cfg, nullptr, &mic) != ESP_OK || mic == nullptr) {
    error = "could not allocate microphone I2S channel";
    return false;
  }
  i2s_std_config_t mic_std = {};
  mic_std.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(profile.input.sample_rate_hz);
  mic_std.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(
      I2S_DATA_BIT_WIDTH_16BIT,
      profile.input.channels == 1 ? I2S_SLOT_MODE_MONO : I2S_SLOT_MODE_STEREO);
  mic_std.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  mic_std.gpio_cfg.bclk = static_cast<gpio_num_t>(profile.mic_bclk_pin);
  mic_std.gpio_cfg.ws = static_cast<gpio_num_t>(profile.mic_ws_pin);
  mic_std.gpio_cfg.dout = I2S_GPIO_UNUSED;
  mic_std.gpio_cfg.din = static_cast<gpio_num_t>(profile.mic_sdin_pin);
  if (i2s_channel_init_std_mode(mic, &mic_std) != ESP_OK || i2s_channel_enable(mic) != ESP_OK) {
    i2s_del_channel(mic);
    error = "could not start microphone I2S channel";
    return false;
  }

  i2s_chan_config_t spk_cfg =
      I2S_CHANNEL_DEFAULT_CONFIG(static_cast<i2s_port_t>(profile.spk_i2s_port), I2S_ROLE_MASTER);
  spk_cfg.dma_desc_num = profile.dma_buffer_count;
  spk_cfg.dma_frame_num = profile.dma_buffer_frames;
  i2s_chan_handle_t spk = nullptr;
  if (i2s_new_channel(&spk_cfg, &spk, nullptr) != ESP_OK || spk == nullptr) {
    i2s_channel_disable(mic);
    i2s_del_channel(mic);
    error = "could not allocate speaker I2S channel";
    return false;
  }
  i2s_std_config_t spk_std = {};
  spk_std.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(profile.output.sample_rate_hz);
  spk_std.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(
      I2S_DATA_BIT_WIDTH_16BIT,
      profile.output.channels == 1 ? I2S_SLOT_MODE_MONO : I2S_SLOT_MODE_STEREO);
  spk_std.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  spk_std.gpio_cfg.bclk = static_cast<gpio_num_t>(profile.spk_bclk_pin);
  spk_std.gpio_cfg.ws = static_cast<gpio_num_t>(profile.spk_ws_pin);
  spk_std.gpio_cfg.dout = static_cast<gpio_num_t>(profile.spk_dout_pin);
  spk_std.gpio_cfg.din = I2S_GPIO_UNUSED;
  if (i2s_channel_init_std_mode(spk, &spk_std) != ESP_OK || i2s_channel_enable(spk) != ESP_OK) {
    i2s_del_channel(spk);
    i2s_channel_disable(mic);
    i2s_del_channel(mic);
    error = "could not start speaker I2S channel";
    return false;
  }
  mic_handle_ = mic;
  spk_handle_ = spk;
  started_ = true;
  return true;
}

bool I2sAudioDevice::read(int16_t* out, std::size_t capacity, std::size_t& count) {
  count = 0;
  if (!started_ || out == nullptr || capacity == 0) return false;
  std::size_t bytes_read = 0;
  const auto result = i2s_channel_read(static_cast<i2s_chan_handle_t>(mic_handle_), out,
                                       capacity * sizeof(int16_t), &bytes_read, 100);
  if (result != ESP_OK) return false;
  count = bytes_read / sizeof(int16_t);
  return count > 0;
}

bool I2sAudioDevice::write(const int16_t* samples, std::size_t count) {
  if (!started_ || samples == nullptr || count == 0) return false;
  std::size_t bytes_written = 0;
  return i2s_channel_write(static_cast<i2s_chan_handle_t>(spk_handle_), samples,
                           count * sizeof(int16_t), &bytes_written, 200) == ESP_OK &&
         bytes_written == count * sizeof(int16_t);
}

void I2sAudioDevice::end() {
  if (!started_) return;
  auto mic = static_cast<i2s_chan_handle_t>(mic_handle_);
  auto spk = static_cast<i2s_chan_handle_t>(spk_handle_);
  i2s_channel_disable(mic);
  i2s_channel_disable(spk);
  i2s_del_channel(mic);
  i2s_del_channel(spk);
  mic_handle_ = nullptr;
  spk_handle_ = nullptr;
  started_ = false;
}

}  // namespace vyron::esp

#else

namespace vyron::esp {

bool I2sAudioDevice::begin(const vyron::audio::BoardAudioProfile&, std::string& error) {
  error = "ESP-IDF I2S driver is not available in this build";
  return false;
}
bool I2sAudioDevice::read(int16_t*, std::size_t, std::size_t& count) {
  count = 0;
  return false;
}
bool I2sAudioDevice::write(const int16_t*, std::size_t) { return false; }
void I2sAudioDevice::end() {}

}  // namespace vyron::esp

#endif
