import datetime as dt
from unittest import mock

from tests.helpers import Case, TODAY
from app import categorize, db, importer, insights, plan, retire, simplefin


class SafeToSpend(Case):
    def test_last_day_of_month_is_not_a_windfall(self):
        self.account(balance=1168)  # minus the $50 cushion = 1118
        for day in (dt.date(2026, 12, 1), dt.date(2026, 12, 31)):
            insights.today = lambda day=day: day
            s = insights.safe_to_spend()
            self.assertEqual((s["safe"], s["days_left"], s["per_day"]), (1118, 30, 37.27))

    def test_per_day_lasts_until_the_next_payday(self):
        self.account(balance=1050)
        db.run("INSERT INTO income_sources(name, schedule, amount, anchor_date) VALUES ('Job','biweekly',500,'2026-06-11')")
        s = insights.safe_to_spend()
        self.assertEqual((s["payday"], s["days_left"], s["per_day"]), ("2026-06-25", 10, 100))

    def test_uses_what_the_bank_says_is_available(self):
        self.account(balance=1000, available=800)
        self.assertEqual(insights.safe_to_spend()["safe"], 750)
        self.assertEqual(plan.forecast(5)["start"], 800)

    def test_an_overdraft_line_is_not_your_money(self):
        self.account(balance=100, available=600)
        self.assertEqual(insights.safe_to_spend()["cash"], 100)

    def test_goal_money_kept_in_savings_does_not_shrink_checking(self):
        self.account(balance=1000)
        plan.save_goal({"name": "Trip", "target": 900, "saved": 300, "held": "elsewhere"})
        self.assertEqual(insights.safe_to_spend()["safe"], 950)
        plan.save_goal({"name": "Laptop", "target": 900, "saved": 200})
        self.assertEqual(insights.safe_to_spend()["safe"], 750)


class BankSync(Case):
    def sync(self, txs, errors=()):
        reply = {"errors": list(errors), "accounts": [{"id": "A", "name": "Checking", "balance": "500", "available-balance": "480", "transactions": txs}]}
        with mock.patch.object(simplefin, "_fetch", return_value=reply), mock.patch.object(db, "setting", side_effect=lambda k, d="": "x" if k == "simplefin_access_url" else d):
            simplefin.sync(days_back=14)

    def t(self, id, amount, pending, days=1, payee="Corner Cafe 0042"):
        return {"id": id, "amount": str(amount), "payee": payee, "pending": pending, "transacted_at": int((dt.datetime.now() - dt.timedelta(days=days)).timestamp())}

    def test_pending_purchase_with_a_new_id_counts_once(self):
        self.sync([self.t("p1", -12.5, True)])
        db.run("UPDATE transactions SET category='Gifts & Donations', category_locked=1, notes='birthday'")
        self.sync([self.t("z9", -15.0, False)])  # posts under a new ID, with the tip added
        rows = db.q("SELECT id, amount, category, notes FROM transactions")
        self.assertEqual(rows, [{"id": "sf:z9", "amount": -15.0, "category": "Gifts & Donations", "notes": "birthday"}])

    def test_pending_is_kept_when_the_bank_had_a_problem(self):
        self.sync([self.t("p1", -12.5, True)])
        self.sync([], errors=["Bank is down"])
        self.assertEqual(len(db.q("SELECT id FROM transactions")), 1)

    def test_pending_the_bank_still_sends_is_kept(self):
        self.sync([self.t("p1", -12.5, True)])
        self.sync([self.t("p1", -12.5, True)])
        self.assertEqual(len(db.q("SELECT id FROM transactions")), 1)


class Payoff(Case):
    def test_deferred_interest_lands_when_a_promo_runs_out(self):
        p = plan._simulate(600, 24, 50, promo_balance=600, promo_months=6, promo_age=0)
        # 2% a month on 600, 550, 500, 450, 400, 350 = 57
        self.assertAlmostEqual(p["back_interest"], 57.0, places=2)
        older = plan._simulate(600, 24, 50, promo_balance=600, promo_months=6, promo_age=6)
        self.assertAlmostEqual(older["back_interest"], 129.0, places=2)

    def test_no_back_interest_when_cleared_in_time(self):
        p = plan._simulate(600, 24, 100, promo_balance=600, promo_months=6, promo_age=6)
        self.assertEqual((p["months"], p["interest"], p["back_interest"]), (6, 0, 0))


class Categories(Case):
    def test_rent_is_spending_even_when_paid_online(self):
        self.assertEqual(categorize.guess("", "RENT ONLINE PAYMENT", -1200), "Housing")

    def test_card_payment_is_still_a_transfer(self):
        self.assertEqual(categorize.guess("", "ONLINE PAYMENT THANK YOU", -80), "Transfer")

    def test_national_stores(self):
        for name, cat in (("KROGER #12", "Groceries"), ("EXXON 99", "Gas"), ("HOME DEPOT", "Shopping"), ("XFINITY", "Phone & Internet")):
            self.assertEqual(categorize.guess("", name, -5), cat, name)

    def test_roth_limit_2027(self):
        self.assertEqual(retire.LIMITS[2027], 7500)


class Import(Case):
    CSV = "Date,Description,Amount\n06/01/2026,COFFEE,-4.50\n06/01/2026,COFFEE,-4.50\n06/02/2026,PAYROLL,900.00\n"

    def test_same_file_twice_adds_nothing(self):
        self.account()
        self.assertEqual(importer.commit(self.CSV, "chk")["added"], 3)  # two real coffees both count
        self.assertEqual(importer.commit(self.CSV, "chk")["added"], 0)

    def test_debit_credit_columns(self):
        self.account()
        importer.commit("Date,Description,Debit,Credit\n06/01/2026,SHOES,60.00,\n06/02/2026,PAYROLL,,900.00\n", "chk")
        self.assertEqual([r["amount"] for r in db.q("SELECT amount FROM transactions ORDER BY date")], [-60, 900])

    def test_balance_comes_from_the_statement(self):
        for rows, name in ((["06/03/2026,B,-5.00,95.00", "06/01/2026,A,100.00,100.00"], "new first"), (["06/01/2026,A,100.00,100.00", "06/03/2026,B,-5.00,95.00"], "old first")):
            self.setUp()
            self.account(balance=0)
            r = importer.commit("Date,Description,Amount,Balance\n" + "\n".join(rows) + "\n", "chk")
            self.assertEqual((r["balance"], insights.accounts()[0]["balance"]), (95, 95), name)

    def test_an_old_statement_does_not_undo_a_newer_balance(self):
        self.account(balance=500, balance_date="2026-06-10")
        importer.commit("Date,Description,Amount,Balance\n06/01/2026,A,-1.00,20.00\n", "chk")
        self.assertEqual(insights.accounts()[0]["balance"], 500)

    def test_junk_is_refused_in_plain_words(self):
        with self.assertRaisesRegex(ValueError, "doesn't look like a CSV"):
            importer.parse("\x00\x01\x02\ufffd\ufffd,\x03\n\x04\x05,\x06\n")

    def test_backer_recognizes_the_account_a_file_belongs_to(self):
        self.account("other")
        self.account()
        importer.commit(self.CSV, "chk")
        self.assertEqual(importer.preview(self.CSV, None)["same_account"], "chk")


class Honest(Case):
    def test_income_ignores_months_before_your_data(self):
        for m in (3, 4, 5):
            for d in (1, 15):
                self.tx("p%d%d" % (m, d), "2026-%02d-%02d" % (m, d), 1000, "ACME PAYROLL", "Paycheck")
        from app import income
        self.assertEqual(insights.income_report()["avg_month_6"], 2000)
        s = income.stability()
        self.assertEqual((s["score"], s["zero_months"], s["salary"]), (100, 0, 1800))

    def test_net_worth_this_month(self):
        self.account()
        self.tx("a", "2026-05-31", 999, "old")
        self.tx("b", "2026-06-01", 900, "PAY")
        self.tx("c", "2026-06-14", -170, "SHOES")
        self.assertEqual(insights.net_worth_change(TODAY.replace(day=1)), 730)

    def test_always_use_this_category_works_with_store_numbers(self):
        from app import server
        self.account()
        self.tx("1", "2026-06-01", -5, "ZIPPY MART #0412 DAYTON OH")
        self.tx("2", "2026-06-02", -6, "ZIPPY MART #0977 DAYTON OH")
        key = categorize.merchant_key("", "ZIPPY MART #0412 DAYTON OH")
        r = server.api_tx_update({}, {"id": "1", "category": "Groceries", "apply_rule": True, "pattern": key})
        self.assertEqual(r["also_changed"], 1)
        self.assertEqual(categorize.guess("", "ZIPPY MART #1 DAYTON OH", -5), "Groceries")

    def test_money_in_never_disappears(self):
        self.assertEqual(categorize.guess("", "VENMO CASHOUT", 45), "Other Income")
        self.assertEqual(categorize.guess("", "BEST BUY REFUND", 50), "Gaming & Tech")

    def test_no_price_is_not_a_total_loss(self):
        from app import invest
        self.account("inv", "investment")
        db.run("INSERT INTO holdings(account_id, symbol, quantity, cost_basis) VALUES ('inv','VOO',3,1500)")
        p = invest.portfolio()
        self.assertEqual((p["total"], p["gain"]), (1500, 0))

    def test_rent_counts_before_you_add_it_as_a_bill(self):
        self.account(balance=2000)
        for m in (4, 5, 6):
            self.tx("r%d" % m, "2026-%02d-01" % m, -1150, "MAPLEWOOD APTS RENT WEB PMT", "Housing")
        s = insights.safe_to_spend()
        self.assertEqual((s["safe"], s["upcoming"][0]["due"]), (800, "2026-07-01"))
        db.run("INSERT INTO bills(name, amount, due_day, match) VALUES ('Rent', 1150, 1, 'MAPLEWOOD APTS')")
        self.assertEqual(insights.safe_to_spend()["safe"], 800)  # never counted twice
        self.assertEqual(insights.detect_subscriptions(), [])
