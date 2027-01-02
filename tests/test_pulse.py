"""Signal checks with original analytic inputs."""
from math import sin, pi, tan
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff_histories import compare_histories
from dynadiff_pulse import bounds, CLASSES, filtered, filter_node
from examples.pulse_demo import generate


class PulseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)/"runs"

    def test_response(self):
        rate = 20000
        for cfc in CLASSES:
            for freq in (cfc, 3*cfc):
                wave = [sin(2*pi*freq*i/rate) for i in range(6000)]
                gain = 1/(1+(tan(pi*freq/rate)/tan(pi*2.0775*cfc/rate))**4)
                out = filtered(wave, rate, cfc)
                self.assertLess(max(abs(y-gain*x) for x,y in zip(wave[2000:4000],out[2000:4000])),1e-9)
            self.assertAlmostEqual(filtered([3.]*201, rate, cfc)[100], 3.)

    def test_reject_bad_sampling(self):
        for n, rate, c in [(30,10000,60),(1000,5000,600),(800,10000,80)]:
            with self.assertRaises(ValueError):
                filtered([0]*n,rate,c)
        with self.assertRaisesRegex(ValueError, "uniform"):
            filter_node([(0,),(.1,),(.3,)], "ms", 60)

    def test_multiple_crossings_and_clipping(self):
        def span(xs):
            return bounds([(i,0,0,0,x) for i,x in enumerate(xs)], 1)
        self.assertEqual(span([0,2,0,2,0]),(.5,3.5))
        self.assertEqual(span([0,2,0,2]),(.5,None))
        self.assertEqual(span([2,0,2,0]),(None,None))

    def test_reference_preserves_force_delay(self):
        for shift in (0, 7):
            run = self.folder/str(shift)
            run.mkdir(parents=True)
            with (run/"nodout").open("w") as n, (run/"rcforc").open("w") as r:
                for i,x in enumerate([0,-2,-4,-2,0]):
                    print(f"(at time {i+shift})\nnodal point x-accl y-accl z-accl\n1 {x} 0 0",file=n)
                    print(f"slave 1 time {i+shift} x {int(i==3)} y 0 z 0",file=r)
        options = dict(align_node=1, pulse_threshold=1, time_unit="ms", accel_unit="g")
        report = compare_histories(self.folder/"0", self.folder/"7", **options)
        self.assertEqual(report["processing"]["origins"],[.5,7.5])
        node, force = report["rows"]
        self.assertEqual(node["duration"],[3,3,0])
        self.assertEqual(force["metrics"]["X"]["time"],[2.5,2.5,0])
        self.assertAlmostEqual(node["metrics"]["X"]["delta_v"][0],-.008*9.80665)
        self.assertNotIn("delta_v",node["metrics"]["Resultant"])
        self.assertTrue(report["changed"])

    def test_demo(self):
        generate(self.folder)
        r = compare_histories(self.folder/"base",self.folder/"revised",cfc=60,
                              time_unit="ms",accel_unit="m/s2",pulse_threshold=5,align_node=101)
        row = r["rows"][0]
        self.assertAlmostEqual(row["metrics"]["X"]["delta_v"][0],-.6,places=5)
        self.assertAlmostEqual(row["metrics"]["X"]["delta_v"][1],-.72,places=5)
        self.assertGreater(row["overlays"]["candidate"]["X"]["peak"]["absolute"],5)

    def test_option_errors(self):
        generate(self.folder)
        for opts in (dict(cfc=60),dict(align_node=101),dict(pulse_threshold=float("nan")),
                     dict(pulse_threshold=1,align_node=99),dict(pulse_threshold=100,align_node=101),
                     dict(accel_unit="g")):
            with self.assertRaises(ValueError):
                compare_histories(self.folder/"base",self.folder/"revised",**opts)
