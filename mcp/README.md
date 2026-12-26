# Backer in Claude Desktop

This lets Claude (in the Claude Desktop app) look at your Backer numbers and answer questions like
"how much is safe to spend this week?" or "what did I spend on food in November vs October?".
It runs on your PC, reads Backer's own `data\backer.db` with Backer's own code (so the numbers match the app),
and sends nothing anywhere except what Claude needs to answer you in the chat.

You need the same Python that runs Backer (Python 3.9 or newer). Backer can stay open while you use it.

## Install (easy way: the extension file)

1. In Backer, open **Settings > Let Claude read Backer** and click **Download Backer.mcpb**.
   (Or open a Command Prompt in the Backer folder and run `py -3 mcp\build_mcpb.py`, which makes `mcp\Backer.mcpb`.)
2. Open Claude Desktop > **Settings > Extensions > Advanced settings > Install Extension...** and pick the `Backer.mcpb` you downloaded.
3. When it asks for **Backer folder**, pick your Backer folder (the one with `Start Backer.bat` in it). Click Install.
4. Start a new chat and ask "What's my Safe to spend?". Claude asks before using each tool the first time.

The extension runs the server from your Backer folder, so Backer updates are picked up automatically.

## Install (manual way: config file)

1. Claude Desktop > **Settings > Developer > Edit Config**. It opens `claude_desktop_config.json`.
2. Copy the `backer` entry from `mcp\claude_desktop_config_example.json` into `mcpServers`.
   Replace `C:\\Users\\YOUR-NAME\\Desktop\\Backer` with your real Backer folder (keep the double backslashes).
3. Quit Claude Desktop fully (tray icon > Quit) and open it again.

## If it won't connect (Python command)

The extension starts Python with `py -3` (the Python launcher that comes with python.org installs, the same one
`Start Backer.bat` tries first). If you only have `python` (for example Python from the Microsoft Store):
use the manual way and change `"command": "py"` to `"command": "python"` and remove `"-3",` from args.
If neither works, use the full path to `python.exe` as the command (find it by running `py -0p` or `where python`).
Logs: Claude Desktop > Settings > Developer > backer > Open Logs Folder (`mcp-server-backer.log`).

## What Claude can see (read-only)

| Tool | What it shows |
|---|---|
| get_overview | Safe to spend (+ per day), checking cash, savings (separate), credit owed, investments + retirement, net worth, this month vs last |
| list_accounts | Accounts, type, bank, balance |
| search_transactions | Transactions by text, category, account, dates, amount (up to 200) |
| spending_by_category / compare_months | Spending per category for any dates, or month vs month |
| upcoming_bills / expected_paychecks | Bills due and paychecks coming in the next N days |
| budgets_and_goals | Budgets with rollover, savings goals |
| subscriptions | Recurring charges, yearly cost, price changes |
| roth_ira | Roth value, what you put in, growth, room left this year |
| investments | Holdings and gains (last saved prices; it doesn't go online) |
| radar_alerts / todo | Weird-charge radar and Backer's to-do list |
| wishlist | Wishlist with cool-off and prices |
| what_if_purchase | The odds of running low with and without a purchase |

## What Claude can change (asks you every time)

- **add_wishlist_item**: add something to your wishlist.
- **set_transaction_category**: change a transaction's category (optionally save a rule for that store).
- **mark_todo**: mark a to-do done, dismissed, or snoozed for 3 days (same as the buttons in Backer).

It can't move money, see or change bank logins, SimpleFIN, API keys or settings, or delete anything.

## Remove it

Claude Desktop > Settings > Extensions > Backer > Uninstall (or delete the `backer` entry from the config file).
Your Backer data isn't touched.
