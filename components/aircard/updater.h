#pragma once
// The update in Home Assistant. The work is done by device/update.sh next to the program; this starts it, reads what it
// found and shows how far a download is. Nothing is installed without a click.
#ifdef USE_HOST
#include "esphome/core/defines.h"
#ifdef USE_UPDATE
#include <string>
#include <sys/types.h>
#include "esphome/components/update/update_entity.h"
#include "esphome/core/component.h"

namespace esphome::aircard {

class Updater final : public update::UpdateEntity, public PollingComponent {
 public:
  void set_version(const std::string &version, const std::string &url);
  float get_setup_priority() const override { return setup_priority::AFTER_WIFI; }
  void setup() override;
  void loop() override;
  void update() override { this->check(); }
  void check() override { this->start_("check"); }
  void perform(bool force) override;
  void dump_config() override;
  bool busy() const { return this->child_ > 0; }

 protected:
  void start_(const char *what);
  void finished_(int code);
  void read_offer_();
  std::string version_, script_, store_;
  pid_t child_{0};
  int out_{-1};
  std::string said_;
  uint32_t looked_{0};
  bool installing_{false}, wanted_{false}, checked_{false}, up_{false};
};

}  // namespace esphome::aircard
#endif
#endif
