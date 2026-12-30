// Independent scenario for Lockstep Tactics. Link to the existing engine externally.
#include <lockstep/replay.hpp>
#include <iostream>
#include <string_view>

int main(int argc, char** argv) {
    if (argc != 2 && argc != 3) return 2;
    if (argc == 3 && std::string_view(argv[2]) != "--long") return 2;
    const std::string_view which(argv[1]);
    if (which != "baseline" && which != "candidate") return 2;
    const bool candidate = which == "candidate";
    auto replay = lockstep::record(73, argc == 3 ? 5000 : 12, [=](const lockstep::World& world) {
        using lockstep::Command;
        const auto tick = world.tick + 1;
        const auto& unit = world.units.front();
        std::vector<Command> commands;
        // A missing actor has no effect on either simulation.
        if (tick == 2 && candidate) commands.push_back(Command::attack(unit.owner, 888, 99));
        // Missing targets clear the order, but retain different target IDs.
        if (tick == 4) commands.push_back(Command::attack(unit.owner, unit.id, candidate ? 91 : 90));
        if (tick == 8) commands.push_back(Command::move(unit.owner, unit.id, 7, 7));
        return commands;
    });
    std::cout << lockstep::to_text(replay);
}
