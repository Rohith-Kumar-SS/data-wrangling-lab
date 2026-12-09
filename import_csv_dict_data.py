import csv

csvfile = open('data-text.csv')
reader = csv.DictReader(csvfile)

for row in reader:
    print(row)
