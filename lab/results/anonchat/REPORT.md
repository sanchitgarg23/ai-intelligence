# Second app (anonchat): 5 incidents

Kept apart from the shop's results. Five incidents are too few to say which method is better.

| Method | Strict | Second score | Right action | Tokens |
|---|---|---|---|---|
| single | 3 of 5 | 4 of 5 | 4 of 5 | 386422 |
| team | 2 of 5 | 4 of 5 | 4 of 5 | 1511870 |

| Fault | Release? | Method | Agent said | Truth | Strict | Confidence | Status |
|---|---|---|---|---|---|---|---|
| N1 | yes | single | code_bug / chat-server | code_bug / chat-server | right | 80 | answered |
| N1 | yes | team | code_bug / chat-server | code_bug / chat-server | right | 70 | answered |
| N2 | yes | single | resource_leak / chat-server | resource_leak / chat-server | right | 85 | answered |
| N2 | yes | team | code_bug / chat-server | resource_leak / chat-server | wrong | 75 | answered |
| N3 | no | single | dependency_outage / redis | dependency_outage / redis | right | 80 | answered |
| N3 | no | team | dependency_outage / redis | dependency_outage / redis | right | 55 | answered |
| N4 | no | single | unknown / redis | configuration_error / redis | wrong | 35 | answered |
| N4 | no | team | unknown / chat-server | configuration_error / redis | wrong | 25 | answered |
| N5 | no | single | bad_data / chat-server | bad_data / redis | wrong | 70 | answered |
| N5 | no | team | bad_data / chat-server | bad_data / redis | wrong | 50 | answered |
