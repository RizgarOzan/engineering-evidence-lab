// Compare independent runs. Both builds use the same bounded input profile.
#include <array>
#include <charconv>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef FRAMECHECK_ENGINE
#include <lockstep/fields.hpp>
#include <lockstep/replay.hpp>
#endif

using Word = std::uint32_t;
using Checksum = std::uint64_t;
using Command = std::array<Word, 6>;
struct Frame {
    Checksum hash;
    std::vector<Command> inputs;
};
struct Trace {
    Checksum seed;
    std::vector<Frame> frames;
};

std::string hex(Checksum value) {
    std::ostringstream out;
    out << std::hex << std::setw(16) << std::setfill('0') << value;
    return out.str();
}

class Reader {
    std::ifstream stream;
    std::istringstream row;
    unsigned line = 0;
    [[noreturn]] void fail(const std::string& why) const {
        throw std::runtime_error("line " + std::to_string(line) + ": " + why);
    }
    void begin(const char* tag) {
        ++line;
        std::array<char, 256> buf{};
        if (!stream.getline(buf.data(), buf.size()) || stream.eof())
            fail("truncated or oversized line");
        row.clear();
        row.str(std::string(buf.data(), static_cast<size_t>(stream.gcount() - 1)));
        std::string token;
        if (!(row >> token) || token != tag) fail(std::string("expected ") + tag);
    }
    void finish() {
        std::string extra;
        if (row >> extra) fail("unexpected field");
    }
    template<typename T = Word> T number(int base = 10) {
        std::string token;
        if (!(row >> token)) fail("missing field");
        if (base == 16 && token.size() != 16) fail("expected 16 hex digits");
        T result{};
        auto end = token.data() + token.size();
        auto [ptr, err] = std::from_chars(token.data(), end, result, base);
        if (err != std::errc{} || ptr != end) fail("invalid integer");
        return result;
    }
public:
    explicit Reader(const char* path) : stream(path, std::ios::binary) {
        if (!stream) throw std::runtime_error("cannot open file");
    }
    Trace read() {
        begin("lockstep-replay");
        if (number() != 1) fail("unsupported version");
        finish();
        begin("seed");
        Trace trace{number<Checksum>(), {}};
        finish();
        begin("ticks");
        const auto count = number();
        if (count == 0 || count > 100000) fail("tick count outside 1..100000");
        finish();
        Word remaining = 250000;
        for (Word tick = 0; tick < count; ++tick) {
            begin("t");
            Frame frame{number<Checksum>(16), {}};
            const auto n = number();
            if (n > 256 || n > remaining) fail("command budget exceeded");
            remaining -= n;
            finish();
            for (Word i = 0; i < n; ++i) {
                begin("c");
                Command input{};
                for (Word& field : input) field = number();
                if (input[0] > 1 || input[2] > 2 || input[3] >= 16 || input[4] >= 16)
                    fail("command outside supported player, order or coordinate range");
                finish();
                frame.inputs.push_back(input);
            }
            trace.frames.push_back(std::move(frame));
        }
        begin("end");
        finish();
        if (stream.peek() != std::char_traits<char>::eof() || stream.bad()) fail("trailing bytes or I/O error");
        return trace;
    }
};

std::string command_diff(const Frame& a, const Frame& b) {
    constexpr std::array labels{"player", "unit_id", "order", "target_x", "target_y", "target_id"};
    if (a.inputs.size() != b.inputs.size())
        return "count: " + std::to_string(a.inputs.size()) + " vs " + std::to_string(b.inputs.size());
    for (size_t i = 0; i < a.inputs.size(); ++i) {
        for (size_t j = 0; j < labels.size(); ++j) {
            if (a.inputs[i][j] != b.inputs[i][j])
                return "command[" + std::to_string(i) + "]." + labels[j] + ": " +
                       std::to_string(a.inputs[i][j]) + " vs " + std::to_string(b.inputs[i][j]);
        }
    }
    return "";
}

#ifdef FRAMECHECK_ENGINE
void advance(lockstep::World& world, const Frame& frame, const char* side) {
    std::vector<lockstep::Command> commands;
    for (auto [player, id, order, x, y, target] : frame.inputs) {
        commands.push_back({player, id, static_cast<lockstep::Order>(order),
                            static_cast<std::int32_t>(x), static_cast<std::int32_t>(y), target});
    }
    lockstep::step(world, commands);
    const auto actual = lockstep::hash(world);
    if (actual != frame.hash)
        throw std::runtime_error(std::string(side) + " checksum mismatch at tick " +
                                 std::to_string(world.tick) + ": recorded " + hex(frame.hash) +
                                 ", computed " + hex(actual));
}
#endif

int compare(const Trace& a, const Trace& b) {
    if (a.seed != b.seed) throw std::runtime_error("different seeds");
    if (a.frames.size() != b.frames.size()) throw std::runtime_error("different tick counts");
#ifdef FRAMECHECK_ENGINE
    auto wa = lockstep::make_world(a.seed);
    auto wb = lockstep::make_world(b.seed);
#endif
    // Buffer until validation succeeds. A bad last checksum invalidates the entire report.
    std::ostringstream out;
    out << "tick\tstatus\tbaseline\tcandidate\tinput_diff\tstate_diff\tleft_count\tright_count\n";
    bool was_split = false, changed = false;
    for (size_t i = 0; i < a.frames.size(); ++i) {
        const auto& left = a.frames[i];
        const auto& right = b.frames[i];
        const std::string inputs = command_diff(left, right);
        const bool split = left.hash != right.hash;
        std::string detail;
#ifdef FRAMECHECK_ENGINE
        advance(wa, left, "baseline");
        advance(wb, right, "candidate");
        if (split) detail = lockstep::first_difference(wa, wb);
#else
        if (split) detail = "recorded checksums differ";
#endif
        const char* status = split ? (was_split ? "drift" : "split")
                                  : was_split ? "rejoin" : !inputs.empty() ? "input-only" : "match";
        changed |= split || !inputs.empty();
        was_split = split;
        out << i + 1 << '\t' << status << '\t' << hex(left.hash) << '\t' << hex(right.hash)
            << '\t' << inputs << '\t' << detail << '\t' << left.inputs.size()
            << '\t' << right.inputs.size() << '\n';
    }
    std::cout << out.str();
    return changed ? 1 : 0;
}

Trace load(const char* path) {
    try {
        return Reader(path).read();
    } catch (const std::runtime_error& e) {
        throw std::runtime_error(std::string(path) + ": " + e.what());
    }
}

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "usage: framecheck BASELINE.replay CANDIDATE.replay\n";
        return 2;
    }
    try {
        auto left = load(argv[1]);
        auto right = load(argv[2]);
        return compare(left, right);
    } catch (const std::exception& e) {
        std::cerr << "framecheck: " << e.what() << '\n';
        return 2;
    }
}
