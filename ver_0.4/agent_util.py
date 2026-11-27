import json

def print_value(input_value):
  print(json.dumps(
    input_value,
    ensure_ascii=False,
    indent=2
  ))