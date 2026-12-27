# A production is only safe to fold extra quantity into while it's still
# purely "pending" - confirmed but nothing has actually been consumed or
# produced against it yet. Once it's in progress, leave it alone and raise
# a separate MO instead.

RM_PENDING_STATE = 'confirmed'
