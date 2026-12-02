from agents.coordinator import coordinator


while True:

    user_input = input("\nUser: ")

    if user_input.lower() == "exit":
        break

    response = coordinator(user_input)

    print("\nAgent:")
    print(response)