import unittest
from unittest import mock

from test_run_pairtree import RunnerContract, run_orchard


class OrchardRunnerTests(RunnerContract, unittest.TestCase):
    tool = "orchard"
    runner = run_orchard

    def test_all_declared_orchard_options_and_missing_n_i_rejected(self):
        command = self.runner.native_command("in.ssm", "in.params.json", "out.npz", self.settings, 8001)
        self.assertEqual(command[command.index("-s") + 1], "8001")
        for flag, key in (("-n", "num_cpu_cores"), ("-i", "num_instances"), ("-k", "beam_width"),
                ("-e", "expansion_factor"), ("-f", "branching_factor"), ("-x", "max_placements"),
                ("-w", "node_order"), ("-m", "model")):
            self.assertEqual(command[command.index(flag) + 1], str(self.settings[key]))
        for flag in ("-p", "-z", "-r", "-d"):
            self.assertNotIn(flag, command)
        for flag in ("-n", "-i"):
            missing = command.copy()
            index = missing.index(flag)
            del missing[index:index + 2]
            with mock.patch.object(self.runner.subprocess, "run") as launch:
                with self.assertRaisesRegex(self.runner.CaseFailure, "explicit -n and -i"):
                    self.runner.execute(self.panel, "validation", "inference", "orchard-new", [], missing, {}, 8001)
                launch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
