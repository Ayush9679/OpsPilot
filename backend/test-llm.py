from app.core.llm import get_llm


def main():

    llm = get_llm()

    response = llm.invoke(
        "What is business operations automation? "
        "Explain in two sentences."
    )

    print("\nLLM Response:\n")
    print(response.content)

    print("\nLLM connection successful.")


if __name__ == "__main__":
    main()