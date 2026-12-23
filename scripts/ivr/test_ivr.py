import json, os, unittest
from ivr import decide, mask, digits
R = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules.example.json")))
S = {"routing": "123456780", "account": "9876543210"}
class T(unittest.TestCase):
    def test_waits_for_quiet(self): self.assertIsNone(decide("current or previous customer? yes or no", .2, R, S))
    def test_yesno_waits_for_question(self): self.assertIsNone(decide("are you a current or previous customer?", 1, R, S))
    def test_yes(self): self.assertEqual(decide("current or previous customer? Yes or no?", 1, R, S), ("key", "1"))
    def test_say(self): self.assertEqual(decide("your payment options are x or say main menu", 1, R, S), ("say", "make a payment"))
    def test_secret_suffix(self): self.assertEqual(decide("what's your checking account number?", 1, R, S), ("key", "9876543210#"))
    def test_stop_wins(self): self.assertEqual(decide("say yes to authorize. what's your routing number", 5, R, S)[0], "stop")
    def test_readback_partial_waits(self): self.assertIsNone(decide("That routing number was 1 2 3", 1, R, S))
    def test_readback_ok(self): self.assertEqual(decide("That routing number was 1 2 3 4 5 6 7 eight zero. Is that correct? yes or no", 1, R, S), ("key", "1"))
    def test_readback_bad(self): self.assertEqual(decide("That routing number was 1 2 3. Is that correct? yes or no", 1, R, S)[0], "mismatch")
    def test_mask_words(self): self.assertNotIn("three", mask("that was two zero three three six"))
unittest.main()
