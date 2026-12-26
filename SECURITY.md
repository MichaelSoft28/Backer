# Security

**Found a problem?** Please don't post it publicly first. Use **Security → Report a vulnerability** on this repository, and say what someone could do and how to repeat it. Never include your real bank data.

## How Backer protects you

- **It only answers this computer.** Requests from other websites, or under any other address, are refused on every page.
- **Keys are encrypted by Windows.** Your bank link and AI key can only be opened by your Windows account on your PC.
- **It never sees your bank password,** and the bank link is read-only.
- **Phone access is off** until you turn it on. Then it takes a one-time code plus a PIN, and wrong guesses lock it for longer each time.
- **Outside text is never treated as code.** A Content-Security-Policy blocks scripts from anywhere else.
- **Opening a page can't change data.** Saving needs a header that other websites can't send.
- **It has no updater.** You get new versions from this page yourself, so nothing can push code to your computer.

## Check it yourself

Run `python -m app.security_check` in the folder. It attacks a throwaway copy with made-up data. It also asks your real database a few yes/no questions without printing anything private. Add `--fake-only` to skip that part.

## Limits

No app is unhackable.

- **Your transactions aren't encrypted,** only the keys are. Anyone who can use your Windows account can read `data/backer.db`. Turn on BitLocker or device encryption, and lock your PC.
- **Phone access isn't encrypted on your Wi-Fi.** Only use it at home, on a network you trust.
- **Cloud AI sees what you ask about.** If you add a Claude key, the numbers needed for the answer go to Anthropic. The local option keeps them on your PC.
- **SimpleFIN is a separate company.** If you use bank sync, read its privacy policy too.
