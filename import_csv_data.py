import csv

csvfile = open('data-text.csv')
reader = csv.reader(csvfile)

for row in reader:
    print(row)
