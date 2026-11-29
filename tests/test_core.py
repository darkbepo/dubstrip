import os, shutil, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import audio_core as core
from audio_lang_id import ffprobe_audio_streams
import make_fixtures


class ParseEpisodeInfo(unittest.TestCase):
    def p(self, path, roots=()):
        return core.parse_episode_info(path, roots)

    def test_season_folder_and_sxxeyy(self):
        r = self.p("/lib/Shows/Breaking Bad/Season 1/Breaking.Bad.S01E05.mkv", ["/lib/Shows"])
        self.assertEqual((r["kind"], r["show"], r["season"], r["episode"]), ("episode", "Breaking Bad", 1, 5))

    def test_no_season_folder_uses_parent(self):
        r = self.p("/lib/The Office/the.office.s03e04.mp4", ["/lib"])
        self.assertEqual((r["show"], r["season"], r["episode"]), ("The Office", 3, 4))

    def test_file_directly_in_root_uses_filename_prefix(self):
        r = self.p("/lib/Some.Show.S02E10.720p.mkv", ["/lib"])
        self.assertEqual((r["show"], r["season"], r["episode"]), ("Some Show", 2, 10))

    def test_1x02_format(self):
        r = self.p("/lib/Show/Season 01/Show - 1x02 - Title.avi", ["/lib"])
        self.assertEqual((r["show"], r["season"], r["episode"]), ("Show", 1, 2))

    def test_season_folder_without_episode_number(self):
        r = self.p("/lib/Show/Season 3/Episode Title.mkv", ["/lib"])
        self.assertEqual((r["kind"], r["season"], r["episode"]), ("episode", 3, None))

    def test_specials(self):
        r = self.p("/lib/Show/Specials/Christmas.mkv", ["/lib"])
        self.assertEqual((r["show"], r["season"]), ("Show", 0))

    def test_movie(self):
        r = self.p("/lib/Movies/Amelie (2001).mkv", ["/lib"])
        self.assertEqual(r["kind"], "movie")

    def test_year_in_title_not_mistaken_for_episode(self):
        self.assertEqual(self.p("/lib/Movies/2001 A Space Odyssey.mkv", ["/lib"])["kind"], "movie")


class FindMkvpropedit(unittest.TestCase):
    def test_found_in_mkvtoolnix_folder_when_not_on_path(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as pf:
            d = os.path.join(pf, "MKVToolNix")
            os.makedirs(d)
            open(os.path.join(d, "mkvpropedit.exe"), "w").close()
            env = {"ProgramFiles": pf, "PATH": "/nowhere"}
            with mock.patch.object(core.sys, "platform", "win32"), \
                 mock.patch.dict(core.os.environ, env, clear=True), \
                 mock.patch.object(core.shutil, "which", return_value=None):
                self.assertEqual(core.find_mkvpropedit(), os.path.join(d, "mkvpropedit.exe"))
                self.assertTrue(core.os.environ["PATH"].startswith(d))  # so plain "mkvpropedit" calls work

    def test_not_found(self):
        from unittest import mock
        with mock.patch.object(core.sys, "platform", "win32"), \
             mock.patch.dict(core.os.environ, {"ProgramFiles": "/nope"}, clear=True), \
             mock.patch.object(core.shutil, "which", return_value=None):
            self.assertIsNone(core.find_mkvpropedit())


class ScanAndRemove(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = tempfile.mkdtemp()
        make_fixtures.build(cls.src)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.src, ignore_errors=True)

    def setUp(self):
        self.lib = tempfile.mkdtemp()
        shutil.copytree(self.src, self.lib, dirs_exist_ok=True)
        self.logs = []

    def tearDown(self):
        shutil.rmtree(self.lib, ignore_errors=True)

    def scan(self, **kw):
        media, errors = core.scan([self.lib], ["eng"], log=self.logs.append, **kw)
        self.assertEqual(errors, [])
        return {os.path.basename(m.path): m for m in media}

    def flagged(self, mf):
        return [(t.position, t.reason) for t in mf.flagged_tracks]

    def test_scan_flags(self):
        m = self.scan()
        self.assertEqual(len(m), 8)
        self.assertEqual(self.flagged(m["Breaking.Bad.S01E01.Pilot.mkv"]), [(1, "lang")])
        self.assertEqual(self.flagged(m["Breaking.Bad.S01E02.mkv"]), [(1, "commentary")])
        self.assertEqual(self.flagged(m["Breaking.Bad.S02E01.mkv"]), [])
        self.assertEqual(self.flagged(m["Breaking.Bad.S02E02.mkv"]), [(1, "lang"), (2, "lang")])
        self.assertEqual(self.flagged(m["Amelie (2001).mkv"]), [(0, "lang")])
        self.assertEqual(m["Breaking.Bad.S01E01.Pilot.mkv"].show, "Breaking Bad")

    def test_commentary_toggle_off(self):
        m = self.scan(remove_commentary=False)
        self.assertEqual(self.flagged(m["Breaking.Bad.S01E02.mkv"]), [])

    def test_untagged_without_whisper_needs_review_and_is_unticked(self):
        if core.check_tools()["faster_whisper"]:
            self.skipTest("faster-whisper installed")
        mf = self.scan()["Home Video.mkv"]
        self.assertEqual(len(mf.flagged_tracks), 2)
        self.assertTrue(all(t.needs_review and not t.selected for t in mf.flagged_tracks))

    def test_keep_langs_3_letter_and_extra(self):
        media, _ = core.scan([self.lib], ["eng", "fra"])
        m = {os.path.basename(x.path): x for x in media}
        self.assertEqual(self.flagged(m["Amelie (2001).mkv"]), [])

    def test_dry_run_writes_nothing(self):
        m = self.scan()
        before = {p: os.path.getmtime(x.path) for p, x in m.items()}
        counts = core.remove_selected(list(m.values()), ["eng"], apply=False, log=self.logs.append)
        self.assertEqual(counts["done"], 0)
        self.assertGreater(counts["dry"], 0)
        self.assertEqual(before, {p: os.path.getmtime(x.path) for p, x in m.items()})

    def test_apply_removes_only_ticked_tracks(self):
        m = self.scan()
        # Untick one of the two foreign tracks in S02E02, and untick the whole Amelie file.
        s2e2 = m["Breaking.Bad.S02E02.mkv"]
        s2e2.flagged_tracks[1].selected = False
        for t in m["Amelie (2001).mkv"].flagged_tracks:
            t.selected = False
        counts = core.remove_selected(list(m.values()), ["eng"], apply=True, log=self.logs.append)
        langs = lambda name: [s["language"] for s in ffprobe_audio_streams(m[name].path)]
        self.assertEqual(langs("Breaking.Bad.S01E01.Pilot.mkv"), ["eng"])
        self.assertEqual(len(ffprobe_audio_streams(m["Breaking.Bad.S01E02.mkv"].path)), 1)
        self.assertEqual(langs("Breaking.Bad.S02E02.mkv"), ["eng", "spa"])
        self.assertEqual(langs("the.office.s03e04.mp4"), ["eng"])
        self.assertEqual(langs("Amelie (2001).mkv"), ["fra", "eng"])
        # Single-track foreign file must be refused, not emptied.
        self.assertEqual(m["Only Italian.mkv"].status, "skipped")
        self.assertEqual(langs("Only Italian.mkv"), ["ita"])
        self.assertEqual(m["Breaking.Bad.S01E01.Pilot.mkv"].status, "done")
        self.assertFalse([f for _, _, fs in os.walk(self.lib) for f in fs if ".tmp_audiofix" in f])
        self.assertEqual(counts["error"], 0)

    def test_stale_selection_rechecked(self):
        m = self.scan()
        mf = m["Breaking.Bad.S01E01.Pilot.mkv"]
        mf.tracks[0].reason, mf.tracks[0].selected = "lang", True  # pretend the eng track was flagged
        core.remove_selected([mf], ["eng"], apply=True, log=self.logs.append)
        self.assertEqual([s["language"] for s in ffprobe_audio_streams(mf.path)], ["eng"])
        self.assertTrue(any("kept language" in l for l in self.logs))

    def test_cancel_stops_before_next_file(self):
        import threading
        m = self.scan()
        ev = threading.Event(); ev.set()
        counts = core.remove_selected(list(m.values()), ["eng"], apply=True, cancel=ev)
        self.assertEqual(counts["done"], 0)
        self.assertGreater(counts["cancelled"], 0)

    def test_export_import_roundtrip(self):
        m = self.scan()
        m["Breaking.Bad.S02E02.mkv"].flagged_tracks[0].selected = False
        out = os.path.join(self.lib, "list.txt")
        n = core.export_list(list(m.values()), out)
        self.assertEqual(n, 6)
        imported = {os.path.basename(x.path): x for x in core.import_list(out, [self.lib])}
        self.assertEqual([(t.position, t.reason) for t in imported["Breaking.Bad.S02E02.mkv"].selected_tracks],
                         [(2, "lang")])
        self.assertEqual([(t.position, t.reason) for t in imported["Breaking.Bad.S01E02.mkv"].selected_tracks],
                         [(1, "commentary")])


if __name__ == "__main__":
    unittest.main()
