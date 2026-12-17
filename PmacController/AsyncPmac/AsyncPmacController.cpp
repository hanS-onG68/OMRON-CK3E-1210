#include <libssh/libssh.h>
#include <poll.h>
#include <iostream>
#include <string>
#include <vector>
#include <cstring>
#include <chrono>

class PmacGpasciiAsyncClient {
public:
    PmacGpasciiAsyncClient(const std::string& host, const std::string& user, const std::string& pass)
        : host_(host), user_(user), pass_(pass), session_(nullptr), channel_(nullptr) {}

    ~PmacGpasciiAsyncClient() { disconnect(); }

    // 连接阶段仍用阻塞方式，简化初始化；进入 gpascii 后切换为非阻塞
    bool connect() {
        session_ = ssh_new();
        if (!session_) return false;

        ssh_options_set(session_, SSH_OPTIONS_HOST, host_.c_str());
        ssh_options_set(session_, SSH_OPTIONS_USER, user_.c_str());
        int port = 22;
        ssh_options_set(session_, SSH_OPTIONS_PORT, &port);

        if (ssh_connect(session_) != SSH_OK) {
            std::cerr << "Connect failed: " << ssh_get_error(session_) << std::endl;
            return false;
        }

        if (ssh_userauth_password(session_, nullptr, pass_.c_str()) != SSH_AUTH_SUCCESS) {
            std::cerr << "Auth failed: " << ssh_get_error(session_) << std::endl;
            return false;
        }

        channel_ = ssh_channel_new(session_);
        if (!channel_ || ssh_channel_open_session(channel_) != SSH_OK) return false;
        if (ssh_channel_request_pty(channel_) != SSH_OK) return false;
        if (ssh_channel_request_shell(channel_) != SSH_OK) return false;

        // 等待 shell 就绪（简单处理，实际可改为非阻塞轮询）
        std::this_thread::sleep_for(std::chrono::milliseconds(300));

        // 进入 gpascii -2
        std::string cmd = "gpascii -2\n";
        ssh_channel_write(channel_, cmd.c_str(), cmd.size());

        // 等待启动提示（阻塞读一次确认）
        char buf[256];
        int n = ssh_channel_read(channel_, buf, sizeof(buf)-1, 0);
        if (n > 0) {
            buf[n] = '\0';
            if (std::string(buf).find("STDIN") == std::string::npos) {
                // 有时提示信息在后续数据中，这里宽松处理
            }
        }

        // 关键：将 session 切换为非阻塞模式
        ssh_set_blocking(session_, 0);
        return true;
    }

    // 异步发送指令（只负责写入，不等待响应）
    bool sendCommand(const std::string& cmd) {
        if (!channel_) return false;
        std::string line = cmd + "\n";
        int rc = ssh_channel_write(channel_, line.c_str(), line.size());
        return rc == static_cast<int>(line.size());
    }

    // 非阻塞读取：返回本次读到的数据（可能为空）
    std::string pollRead() {
        if (!channel_) return {};
        char buffer[1024];
        std::string result;
        int n;
        // 循环读直到没有更多数据（SSH_AGAIN 或 0）
        while (true) {
            n = ssh_channel_read_nonblocking(channel_, buffer, sizeof(buffer), 0);
            if (n > 0) {
                result.append(buffer, n);
            } else {
                break;  // SSH_AGAIN 或错误/EOF，本次不再继续
            }
        }
        return result;
    }

    // 获取底层 socket fd，用于外部 poll/select
    int getFd() const {
        if (!channel_ || !session_) return -1;
        return ssh_get_fd(session_);
    }

    // 驱动 libssh 内部状态机（在 poll 检测到可读后调用）
    void processInput() {
        if (session_) {
            // 非阻塞模式下处理所有待处理的包
            ssh_execute_message_callbacks(session_);
        }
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

private:
    std::string host_, user_, pass_;
    ssh_session session_;
    ssh_channel channel_;
};

// 使用示例：将异步客户端嵌入 poll 事件循环
int main() {
    PmacGpasciiAsyncClient client("192.168.0.200", "root", "deltatau");
    if (!client.connect()) {
        std::cerr << "Failed to connect" << std::endl;
        return 1;
    }

    // 发送两条指令，不阻塞等待
    client.sendCommand("Motor[1].ActPos");
    client.sendCommand("Motor[1].PosCmd");

    int fd = client.getFd();
    if (fd < 0) return 1;

    struct pollfd pfd;
    pfd.fd = fd;
    pfd.events = POLLIN;

    // 事件循环：最多等待 3 秒
    auto start = std::chrono::steady_clock::now();
    while (std::chrono::steady_clock::now() - start < std::chrono::seconds(3)) {
        int ret = poll(&pfd, 1, 100);  // 100ms 超时，保持循环可控
        if (ret > 0 && (pfd.revents & POLLIN)) {
            // 先让 libssh 处理底层数据包
            client.processInput();
            // 然后非阻塞取出应用层数据
            std::string data = client.pollRead();
            if (!data.empty()) {
                std::cout << "[RECV] " << data;
            }
        }
    }

    return 0;
}