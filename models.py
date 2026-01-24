from dataclasses import dataclass

@dataclass
class CourseInfo:
    """Data class representing course information."""
    course_no: str
    course_name: str
    section_no: str
    max_students: int
    registered_students: int

    @property
    def is_available(self) -> bool:
        """Check if the course section has available seats."""
        return self.registered_students < self.max_students

    def __str__(self) -> str:
        return (f"Course {self.course_no} - {self.course_name} "
                f"(Section {self.section_no}): {self.registered_students}/{self.max_students}")


@dataclass
class Credentials:
    """Student portal credentials."""
    username: str
    password: str