# Chunk 0_6

import pandas as pd
import numpy as np

# STEP 1: Compute order_totals
# Join orders + customers (inner)
odc = inputs['orders'].merge(inputs['customers'], left_on='customer_id', right_on='customer_id', how='inner')
# Join order_items + products (inner)
oip = inputs['order_items'].merge(inputs['products'], left_on='product_id', right_on='product_id', how='inner')
# Join orders x customers to order_items x products via order_id
full = odc[['order_id','name','order_date']].merge(oip[['order_id','price','quantity']], on='order_id', how='inner')
full['item_total'] = full['price'] * full['quantity']
order_totals = full.groupby(['order_id','name','order_date'], as_index=False).agg(total_amount=('item_total', lambda x: round(np.sum(x),2)))
order_totals = order_totals.rename(columns={'name':'customer_name'})

# STEP 2: Compute customer_summary (LEFT JOIN customers X orders X order_totals)
cus_orders = inputs['customers'].merge(inputs['orders'], on='customer_id', how='left')
cus_orders_orders = cus_orders.merge(order_totals[['order_id','total_amount']], on='order_id', how='left')
def safe_nansum(x):
    return round(np.nansum(x), 2)
customer_summary = cus_orders_orders.groupby(['customer_id','name'], as_index=False).agg(
    total_orders = ('order_id', lambda x: x.notnull().sum()),
    total_spent = ('total_amount', safe_nansum)
)

# STEP 3: Compute product_sales
# (LEFT JOIN products to order_items)
prod_items = inputs['products'].merge(inputs['order_items'], on='product_id', how='left')
prod_items['units_sold'] = prod_items['quantity'].fillna(0)
prod_items['revenue'] = prod_items['units_sold'] * prod_items['price']
product_sales = prod_items.groupby(['product_id','product_name'], as_index=False).agg(
    total_units_sold = ('units_sold', np.sum),
    total_revenue = ('revenue', lambda x: round(np.sum(x), 2))
)
