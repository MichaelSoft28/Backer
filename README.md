# Backer

**Know what you can really spend.** Backer is a money app for Windows that runs on your own computer. It adds up your accounts, takes out your bills and what you owe, and tells you what's left until payday.

![Home: cash, safe to spend, and each account as a card](docs/home.jpg)

## Try it in two minutes, no bank needed

1. Install [Python](https://www.python.org/downloads/) 3.9 or newer, if you don't have it.
2. Click the green **Code** button above, choose **Download ZIP**, and unzip it.
3. Double-click **`Try with sample data.bat`**.

It opens in your browser with a made-up person's money, in a throwaway copy. When you want your own, double-click **`Start Backer.bat`**.

*On a Mac or Linux? The sample works there too: run `python3 -m app.demo` in the folder. The real app needs Windows 10 or 11, because it locks your keys with Windows.*

## What it does

- **Safe to spend.** Your cash, minus the next 30 days of bills, card balances, money set aside for goals and a cushion you choose. Then it splits what's left into a daily amount that lasts until payday.
- **Futures.** Thinking about buying something? Backer plays the next 90 days 2,000 times using your own spending and shows your odds of running low, with it and without it.
- **Weird charges.** Double charges, sudden price jumps, tiny test charges and fees, with the dispute message already written.
- **Bills and subscriptions.** It finds repeat charges on its own and tells you when a price goes up.
- **The rest of the basics.** Budgets that roll over, goals, debt payoff, income from any kind of job, investments, and search across everything.

| Would this purchase hurt? | Where the money went |
| --- | --- |
| ![Futures chart with the odds of running low](docs/futures.jpg) | ![Money flowing from paychecks to categories](docs/flow.jpg) |
| **Budgets that roll over** | **Charges that look wrong** |
| ![Budgets](docs/budgets.jpg) | ![A possible double charge](docs/radar.jpg) |

## Getting your own money in

| | Cost | How |
| --- | --- | --- |
| **Statements** | Free | Download a CSV or PDF from your bank and drop it in. Dropping the same file twice never counts anything twice. |
| **Bank sync** | A small fee, paid to SimpleFIN | [SimpleFIN](https://bridge.simplefin.org) is a separate company that connects to your bank. Backer gets a read-only link. |

## Is it safe?

- **Your data is one file on your computer.** Backer has no server, no account and no tracking.
- **It can't move money.** It only reads.
- **It never asks for your bank password.**
- **It only talks to the internet for things you turn on:** bank sync, stock prices, and AI if you add it.

Backer checks itself too: run `python -m app.security_check` and it tries to break into a copy of itself. More in [SECURITY.md](SECURITY.md), including what it doesn't protect against.

## How I built this

Backer puts my accounts, bills and spending in one place. I used Claude extensively to build it, and I had a hand in the design the whole way: what it does, how it looks, and what got cut.

**The biggest lesson was cutting.** Backer kept growing until it had 32 screens, with gold particles, badges, sounds and a year-in-review. The more I used it, the more I realized a lot of it was gimmicks I didn't get much use out of. This version removes them and keeps the parts that answer a real question.

**Problems worth mentioning**
- **"Safe per day" lied at the end of the month.** It divided by the days left in the month, so on the 31st it said the whole balance was safe to spend that day. Now it divides by the days until payday.
- **Purchases could count twice.** Banks often give a purchase a new ID when it goes from pending to posted. Backer now drops the pending copy.
- **It trusted too much.** An early version could be reached by other websites open in the same browser. I had it attacked on purpose, fixed what got through, and kept the attacks as a test.

## Good to know

- It's a personal project, not a bank and not financial advice. Check important numbers with your bank.
- Built for US dollars and US-style dates.
- The AI parts are optional. Without a key or a local model, everything else works the same.

<details>
<summary><b>For developers</b></summary>

Python's standard library, SQLite and plain JavaScript. No packages to install and no build step.

| Folder | What's in it |
| --- | --- |
| `app/server.py` | The local web server, every route, and the checks in front of them |
| `app/insights.py`, `plan.py`, `futures.py` | The money math |
| `app/importer.py`, `simplefin.py` | Statements and bank sync |
| `app/secure.py`, `security_check.py` | Encryption, phone sign-in, and the attacks |
| `app/demo.py` | The sample data |
| `app/web/` | The screens |
| `mcp/` | An optional connector that lets Claude Desktop read Backer |

Run the tests with `python -m unittest discover -s tests`. They use made-up data in a temporary folder. GitHub runs them, plus the security check, on Windows for every push.

</details>

## License

[MIT](LICENSE). The fonts and PDF reader are other people's work, listed in [CREDITS.md](CREDITS.md).
