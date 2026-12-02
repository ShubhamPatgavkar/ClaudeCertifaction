from tools.orders import lookup_order
from tools.refunds import process_refund

def support_agent(user_query):
    
    if "refund" in user_query.lower():

        order = lookup_order("ORD123")

        refund = process_refund("ORD123")

        return f"""
Order Found:
{order}

Refund Result:
{refund}
"""

    return "Support agent handled the request."