class validateMarks:
    def __init__(self, marks):
        self.marks = marks
    def passCriteria(self):
        for m in self.marks:
            if m > 80:
                print("He is first class")
            elif m > 60:
                print("he is passed")
            else:
                print("Failed")


marks = [0]
    # passCriteria(marks)
check = validateMarks(marks)
check.passCriteria()
