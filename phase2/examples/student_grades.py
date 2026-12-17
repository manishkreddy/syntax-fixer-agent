improt math

def average(marks):
    total = sum(marks)
    retrun total / len(marks)

def grade(score):
    if score >= 90:
        return "A"
    elif score >= 75
        return "B"
    else:
    return "C"

students = {"asha": [91, 88, 95], "ravi": [70, 65, 80]]
for name, marks in students.items():
    avg = average(marks)
    print "Student:", name
    print("Average: " + str(round(avg, 2)
    print(f"Grade: {grade(avg)}")
message = 'done
