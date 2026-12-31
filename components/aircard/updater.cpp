#include "updater.h"
#if defined(USE_HOST) && defined(USE_UPDATE)
#include <algorithm>
#include <cstdlib>
#include <fcntl.h>
#include <fstream>
#include <spawn.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include "esphome/components/api/api_server.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

extern char **environ;

namespace esphome::aircard {
static const char *const TAG = "aircard.update";
static const char *const OFFER = "/tmp/update/offer", *const FAILED = "failed";

static std::string env(const char *name, const char *otherwise) {
  const char *v = std::getenv(name);
  return v && *v ? v : otherwise;
}
static std::string first_line(const std::string &path) {
  std::ifstream f(path);
  std::string line;
  std::getline(f, line);
  return line;
}

void Updater::set_version(const std::string &version, const std::string &url) {
  this->version_ = version;
  this->update_info_.title = "Tessera for AirCard";
  this->update_info_.release_url = url;
}

void Updater::setup() {
  this->script_ = env("TESSERA_HERE", "") + "/update.sh";
  if (access(this->script_.c_str(), R_OK) != 0)
    this->script_ = env("TESSERA_DIR", "/mnt/userrw/tessera") + "/update.sh";
  this->store_ = env("TESSERA_STORE", "/mnt/hdata/tessera") + "/new/package";
  this->update_info_.current_version = this->update_info_.latest_version = this->version_;
  this->state_ = update::UPDATE_STATE_NO_UPDATE;
  this->read_offer_();
  // Wi-Fi needs a moment after a start; a failed look is repeated after five minutes, a good one after an hour.
  this->set_timeout("first", 45000, [this]() { this->check(); });
}

void Updater::dump_config() { ESP_LOGCONFIG(TAG, "Updates: version %s, script %s", this->version_.c_str(), this->script_.c_str()); }

void Updater::perform(bool force) {
  if (this->state_ != update::UPDATE_STATE_AVAILABLE && !force) return;
  if (this->child_ > 0) {  // a look for updates is under way: install as soon as it is done, and say so now
    this->wanted_ = !this->installing_;
    if (this->wanted_) {
      this->state_ = update::UPDATE_STATE_INSTALLING;
      this->update_info_.has_progress = false;
      this->publish_state();
    }
    return;
  }
  this->start_("install");
}

void Updater::start_(const char *what) {
  if (this->child_ > 0) return;
  if (access(this->script_.c_str(), R_OK) != 0) return;
  // The program's own sockets must not live on in the script: it outlives this run when it restarts the program.
  for (int fd = 3; fd < 256; fd++) {
    const int flags = fcntl(fd, F_GETFD);
    if (flags >= 0) fcntl(fd, F_SETFD, flags | FD_CLOEXEC);
  }
  int ends[2];
  if (pipe(ends) != 0) return;
  fcntl(ends[0], F_SETFD, FD_CLOEXEC);
  fcntl(ends[0], F_SETFL, O_NONBLOCK);
  posix_spawn_file_actions_t files;
  posix_spawn_file_actions_init(&files);
  posix_spawn_file_actions_addopen(&files, 0, "/dev/null", O_RDONLY, 0);
  posix_spawn_file_actions_adddup2(&files, ends[1], 1);
  posix_spawn_file_actions_adddup2(&files, ends[1], 2);
  posix_spawn_file_actions_addclose(&files, ends[1]);
  char *const argv[] = {const_cast<char *>("sh"), const_cast<char *>(this->script_.c_str()), const_cast<char *>(what), nullptr};
  const int bad = posix_spawn(&this->child_, "/bin/sh", &files, nullptr, argv, environ);
  posix_spawn_file_actions_destroy(&files);
  close(ends[1]);
  if (bad) {
    close(ends[0]);
    this->child_ = 0;
    ESP_LOGW(TAG, "Cannot start the update script (%d)", bad);
    return;
  }
  this->out_ = ends[0];
  this->said_.clear();
  this->installing_ = what[0] == 'i';
  if (this->installing_) {
    this->state_ = update::UPDATE_STATE_INSTALLING;
    this->update_info_.has_progress = false;
    this->publish_state();
  }
}

void Updater::loop() {
  if (!this->up_ && this->checked_ && api::global_api_server != nullptr && api::global_api_server->is_connected(true)) {
    this->up_ = true;  // boot.sh keeps a trial version only after this
    std::ofstream("/tmp/tessera.up") << this->version_ << "\n";
  }
  if (this->child_ <= 0 || millis() - this->looked_ < 500) return;
  this->looked_ = millis();
  char text[256];
  for (ssize_t n; (n = read(this->out_, text, sizeof(text))) > 0;)
    if (this->said_.size() < 2000) this->said_.append(text, n);
  if (this->installing_) {
    struct stat s;
    std::ifstream offer(OFFER);
    std::string version, sum;
    float bytes = 0;
    if (stat(this->store_.c_str(), &s) == 0 && offer >> version >> sum >> bytes && bytes > 0) {
      const float part = std::min(99.0f, 100.0f * s.st_size / bytes);
      if (!this->update_info_.has_progress || part - this->update_info_.progress >= 5) {
        this->update_info_.has_progress = true;
        this->update_info_.progress = part;
        this->publish_state();
      }
    }
  }
  int status = 0;
  if (waitpid(this->child_, &status, WNOHANG) != this->child_) return;
  close(this->out_);
  this->child_ = 0;
  this->finished_(WIFEXITED(status) ? WEXITSTATUS(status) : 1);
}

void Updater::finished_(int code) {
  while (!this->said_.empty() && this->said_.back() == '\n') this->said_.pop_back();
  const size_t cut = this->said_.rfind('\n');
  const std::string last = cut == std::string::npos ? this->said_ : this->said_.substr(cut + 1);
  if (code == 0) {
    ESP_LOGI(TAG, "%s", last.c_str());
  } else {
    ESP_LOGW(TAG, "%s", last.c_str());
  }
  if (!this->installing_) {
    this->checked_ |= code == 0;
    if (this->wanted_) {
      this->wanted_ = false;
      this->start_("install");
      return;
    }
    if (code != 0) this->set_timeout("again", 300000, [this]() { this->check(); });
  } else if (code == 0) {
    return;  // the script is about to restart this program
  }
  const bool failed = this->installing_ && code != 0;
  this->installing_ = false;
  this->update_info_.has_progress = false;
  this->read_offer_();
  if (failed) this->update_info_.summary = "Not installed. " + last + ".\n\n" + this->update_info_.summary;
  this->publish_state();
}

void Updater::read_offer_() {
  std::ifstream offer(OFFER);
  std::string version, rest, note;
  if (!(offer >> version)) {
    this->publish_state();
    return;
  }
  std::getline(offer, rest);
  std::getline(offer, note);
  const bool newer = std::atol(version.c_str()) > std::atol(this->version_.c_str());
  this->update_info_.latest_version = newer ? version : this->version_;
  this->update_info_.summary = note;
  if (newer && first_line(env("TESSERA_DIR", "/mnt/userrw/tessera") + "/" + FAILED) == version)
    this->update_info_.summary = "This version was tried and did not start properly, so the one before came back.\n\n" + note;
  this->state_ = newer ? update::UPDATE_STATE_AVAILABLE : update::UPDATE_STATE_NO_UPDATE;
  this->publish_state();
}

}  // namespace esphome::aircard
#endif
