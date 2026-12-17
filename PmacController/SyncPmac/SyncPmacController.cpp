#include <libssh/libssh.h>
#include <iostream>
#include <string>
#include <cstring>
#include <unistd.h> // for usleep

class PmacGpasciiClient {
public:
    PmacGpasciiClient(const std::string& host, const std::string& user, const std::string& pass)
        : host_(host), user_(user), pass_(pass), session_(nullptr), channel_(nullptr) {}

    ~PmacGpasciiClient() {
        disconnect();
    }

    bool connect() {
        session_ = ssh_new();
        if (!session_) return false;

        ssh_options_set(session_, SSH_OPTIONS_HOST, host_.c_str());
        ssh_options_set(session_, SSH_OPTIONS_USER, user_.c_str());
        int port = 22;
        ssh_options_set(session_, SSH_OPTIONS_PORT, &port);

        if (ssh_connect(session_) != SSH_OK) {
            std::cerr << "Connection failed: " << ssh_get_error(session_) << std::endl;
            return false;
        }

        if (ssh_userauth_password(session_, nullptr, pass_.c_str()) != SSH_AUTH_SUCCESS) {
            std::cerr << "Auth failed: " << ssh_get_error(session_) << std::endl;
            return false;
        }

        // 建立交互式通道
        channel_ = ssh_channel_new(session_);
        if (!channel_) return false;

        if (ssh_channel_open_session(channel_) != SSH_OK) {
            std::cerr << "Channel open failed" << std::endl;
            return false;
        }

        // 关键步骤1：请求 PTY，否则 gpascii 可能无响应
        if (ssh_channel_request_pty(channel_) != SSH_OK) {
            std::cerr << "PTY request failed" << std::endl;
            return false;
        }

        // 关键步骤2：请求交互式 Shell
        if (ssh_channel_request_shell(channel_) != SSH_OK) {
            std::cerr << "Shell request failed" << std::endl;
            return false;
        }

        // 等待 Shell 初始化（视网络情况可稍作延时）
        usleep(500000); // 0.5秒

        // 进入 gpascii 模式（-2 支持符号变量名）
        return sendCommandAndWait("gpascii -2", "STDIN Open", 3);
    }

    // 发送 PMAC 指令并等待特定响应（或超时）
    bool sendPmacCommand(const std::string& cmd, std::string& output, int timeoutSec = 2) {
        if (!channel_) return false;
        
        // 构造带换行的指令
        std::string fullCmd = cmd + "\n";
        if (ssh_channel_write(channel_, fullCmd.c_str(), fullCmd.length()) != SSH_OK) {
            return false;
        }

        // 读取响应（带超时逻辑）
        char buffer[1024];
        int nbytes;
        output.clear();
        time_t start = time(nullptr);

        while (time(nullptr) - start < timeoutSec) {
            nbytes = ssh_channel_read_nonblocking(channel_, buffer, sizeof(buffer) - 1, 0);
            if (nbytes > 0) {
                buffer[nbytes] = '\0';
                output += buffer;
                // 这里可以加入简单的逻辑：如果读到特定结束符（如提示符）可提前退出
                // 对于 gpascii，通常指令返回后会有特定提示或直接回显
            } else if (nbytes < 0) {
                return false; // 读错误
            }
            usleep(100000); // 100ms 轮询间隔
        }
        return !output.empty();
    }

private:
    bool sendCommandAndWait(const std::string& cmd, const std::string& expect, int timeoutSec) {
        std::string out;
        if (!sendPmacCommand(cmd, out, timeoutSec)) return false;
        // 简单的字符串匹配，实际可换成更健壮的解析
        return out.find(expect) != std::string::npos || out.find("gpascii") != std::string::npos;
    }

    void disconnect() {
        if (channel_) {
            ssh_channel_send_eof(channel_);
            ssh_channel_close(channel_);
            ssh_channel_free(channel_);
            channel_ = nullptr;
        }
        if (session_) {
            ssh_disconnect(session_);
            ssh_free(session_);
            session_ = nullptr;
        }
    }

    std::string host_, user_, pass_;
    ssh_session session_;
    ssh_channel channel_;
};

int main() {
    PmacGpasciiClient client("192.168.0.200", "root", "deltatau");
    
    if (!client.connect()) {
        std::cerr << "Failed to enter gpascii mode" << std::endl;
        return 1;
    }

    std::string resp;
    // 示例：读取电机1的实际位置
    if (client.sendPmacCommand("Motor[1].ActPos", resp)) {
        std::cout << "Response: " << resp << std::endl;
    }

    // 示例：发送复位指令（如果需要）
    // client.sendPmacCommand("$$$", resp);

    return 0;
}