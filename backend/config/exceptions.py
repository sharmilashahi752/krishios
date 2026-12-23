from rest_framework.exceptions import APIException


class AIUnavailable(APIException):
    status_code = 503
    default_detail = "The AI service did not answer. Your allowance was not used. Try again in a few minutes."
