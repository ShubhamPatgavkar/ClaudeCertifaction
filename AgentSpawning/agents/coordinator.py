from agents.support import support_agent
from agents.billing import billing_agent


def coordinator(user_query):

    query = user_query.lower()

    if any(word in query for word in
           ["refund", "return", "order"]):

        return support_agent(user_query)

    if any(word in query for word in
           ["payment", "invoice", "charged"]):

        return billing_agent(user_query)

    return "No suitable agent found."