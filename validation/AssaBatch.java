import PBN.BitSetPBNIO;
import PBN.PBN;
import PBN.StateBit;
import userInterface.AssaConsoleLog;
import userInterface.AssaLog;

/**
 * Generate a fixed-start ASSA-PBN trajectory batch and time only the loop.
 *
 * Arguments:
 *   model    weighted .pbn file
 *   initial  initial state in nodeNames order
 *   bound    number of synchronous steps per trajectory
 *   n        number of trajectories
 *
 * The batch timing is printed to stderr.  ASSA's own trajectory/log output is
 * written to stdout and /dev/null; the benchmark discards stdout.
 */
public class AssaBatch {
    public static void main(String[] args) throws Exception {
        String model = args[0];
        String initial = args[1];
        long bound = Long.parseLong(args[2]);
        int n = Integer.parseInt(args[3]);

        AssaLog log = new AssaConsoleLog();
        log.setVerbosityLevel(0);
        BitSetPBNIO io = new BitSetPBNIO(log);
        PBN pbn = io.loadPBN(model);
        int width = pbn.getN();

        StateBit init = new StateBit(width);
        for (int i = 0; i < width && i < initial.length(); i++) {
            if (initial.charAt(i) == '1') {
                init.set(i);
            }
        }

        long t0 = System.nanoTime();
        for (int i = 0; i < n; i++) {
            io.simulate(bound, (StateBit) init.clone(), true, "/dev/null");
        }
        long t1 = System.nanoTime();
        System.err.printf("%.9f%n", (t1 - t0) / 1e9);
    }
}
