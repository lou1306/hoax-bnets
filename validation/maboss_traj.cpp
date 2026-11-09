/*
 * Minimal MaBoSS trajectory-generation harness.
 *
 * Loads a .bnd/.cfg pair, builds the native MaBEstEngine once, and times only
 * the trajectory-generation call.  The trajectory is written to /dev/null.
 *
 * Build with the static-bitset width matching the network size:
 *
 *   g++ -std=c++11 -O2 -DMAXNODES=64 \
 *       -I.../MaBoSS/engine/include \
 *       -I.../MaBoSS/engine/src \
 *       -I.../MaBoSS/engine/src/engines \
 *       maboss_traj.cpp -L.../MaBoSS/engine/lib -lMaBoSS \
 *       -Wl,-rpath,.../MaBoSS/engine/lib -o maboss_traj_64
 */

#include "MaBEstEngine.h"
#include "Network.h"
#include "RunConfig.h"
#include "IStates.h"
#include "Function.h"

#include <chrono>
#include <fstream>
#include <iostream>

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "usage: maboss_traj model.bnd model.cfg\n";
        return 2;
    }
    const char* bnd = argv[1];
    const char* cfg = argv[2];
    try {
        MaBEstEngine::init();

        Network* network = new Network();
        network->parse(bnd, NULL, false, false);

        RunConfig* runconfig = new RunConfig();
        runconfig->parse(network, cfg);
        IStateGroup::checkAndComplete(network);
        network->getSymbolTable()->checkSymbols();

        std::ofstream devnull("/dev/null");
        MaBEstEngine engine(network, runconfig);

        const auto t0 = std::chrono::steady_clock::now();
        engine.run(&devnull);
        const auto t1 = std::chrono::steady_clock::now();
        devnull.close();

        const double seconds =
            std::chrono::duration<double>(t1 - t0).count();
        std::cout << seconds << "\n";

        delete runconfig;
        delete network;
        Function::destroyFuncMap();
    } catch (const std::exception& e) {
        std::cerr << e.what() << "\n";
        return 1;
    }
    return 0;
}
