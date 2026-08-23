"""
cli.py
------
Interactive command-line demo of the KSP conversational AI layer.
Run with:  python3 cli.py
Type 'exit' to quit, 'reset' to start a new conversation.
"""

from chatbot import KSPChatbot


def main():
    bot = KSPChatbot()
    print("KSP Crime Database Assistant (prototype). Type 'exit' to quit.\n")
    while True:
        try:
            utterance = input("Officer: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not utterance:
            continue
        if utterance.lower() in ("exit", "quit"):
            break
        if utterance.lower() == "reset":
            bot = KSPChatbot(store=bot.store)
            print("(conversation reset)\n")
            continue

        reply = bot.handle_turn(utterance)
        print(f"\nAssistant:\n{reply}\n")


if __name__ == "__main__":
    main()
