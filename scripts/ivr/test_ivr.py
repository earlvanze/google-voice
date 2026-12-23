import json, unittest
from brain import Brain, digits, mask
from simulate import LINES, run
TASK = {"goal": "Pay $50.00", "facts": {"amount": "$50.00", "ZIP": "10001"}, "secrets": {"routing": {"when": "routing number"}, "account": {"when": "account number", "suffix": "#"}},
        "rules": [{"match": "current customer", "yesno": True, "key": "1"}, {"match": "routing number", "secret": "routing"}]}
SEC = {"routing": "123456780", "account": "9876543210"}
def brain(answer=None, rules=True):
    t = dict(TASK, rules=TASK["rules"] if rules else [])
    return Brain(t, SEC, (lambda s, u: json.dumps(answer)) if answer else None)
class T(unittest.TestCase):
    def test_waits_for_quiet(self): self.assertIsNone(brain().step("current customer? yes or no", .2))
    def test_yesno_waits_for_question(self): self.assertIsNone(brain().step("are you a current customer", 1))
    def test_rule(self): self.assertEqual(brain().step("current customer? Yes or no?", 1), ("key", "1"))
    def test_final_beats_rules_and_model(self):
        for p in ("To authorize this payment say yes", "Would you like to submit your payment? Press 1", "Press 1 to confirm this payment"):
            self.assertEqual(brain({"action": "key", "value": "1"}).step(p, 5)[0], "ask")
    def test_commit_flag(self): self.assertEqual(brain({"action": "key", "value": "1", "commits": True}).step("Press 1 to continue", 1)[0], "ask")
    def test_unknown_amount(self): self.assertEqual(brain({"action": "say", "value": "yes"}).step("The total is $53.95. Is that right?", 1)[0], "ask")
    def test_known_amount(self): self.assertEqual(brain({"action": "say", "value": "yes"}).step("I heard $50.00. Is that right?", 1), ("say", "yes"))
    def test_invented_number(self): self.assertEqual(brain({"action": "key", "value": "55512"}).step("Enter your PIN", 1)[0], "ask")
    def test_fact_number(self): self.assertEqual(brain({"action": "key", "value": "10001#"}).step("Enter your ZIP", 1), ("key", "10001#"))
    def test_secret_needs_matching_prompt(self): self.assertEqual(brain({"action": "secret", "value": "account"}).step("Enter your PIN", 1)[0], "ask")
    def test_secret(self): self.assertEqual(brain({"action": "secret", "value": "account"}).step("What's your account number?", 1), ("key", "9876543210#"))
    def test_model_never_sees_secrets(self):
        seen = []; b = Brain(TASK, SEC, lambda s, u: seen.append(s + u) or '{"action":"wait"}')
        b.step("The last digits are 9876543210. What next?", 4); self.assertTrue(seen); self.assertFalse(any(v in x for v in SEC.values() for x in seen))
    def test_readback_partial_waits(self): self.assertIsNone(brain().step("That routing number was 1 2 3 4", 1))
    def test_readback_ok(self): self.assertEqual(brain().step("That routing number was 1 2 3 4 5 6 7 eight zero. Is that correct? yes or no", 1), ("key", "1"))
    def test_readback_bad(self): self.assertEqual(brain().step("That routing number was 1 2 3 4 5. Is that correct? yes or no", 1)[0], "ask")
    def test_previously_used_is_not_a_readback(self): self.assertEqual(brain({"action": "say", "value": "no"}).step("a bank account on file that was previously used. The last four are 1 2 1 2. Use it? yes or no", 1), ("say", "no"))
    def test_mask(self): self.assertNotIn("three", mask("that was two zero three three six")); self.assertIn("$19.95", mask("you owe $19.95"))
    def test_done(self): self.assertEqual(brain({"action": "done", "value": "Open 9 to 9"}).step("We are open 9 to 9 today.", 1), ("done", "Open 9 to 9"))
    def test_no_model_hands_over(self): self.assertEqual(brain().step("What is your PIN?", 5)[0], "ask")
unittest.main()
