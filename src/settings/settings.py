import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    def __init__(self):
        self.aws_region: str = os.getenv("AWS_REGION", "us-east-1")
        self.blueprint_name: str = os.getenv("BLUEPRINT_NAME", "invoice-extraction")
        self.output_s3_uri: str = os.getenv("OUTPUT_S3_URI", "")
        self.profile_arn: str = os.getenv(
            "PROFILE_ARN",
            "arn:aws:bedrock:us-east-1:123456789012:data-automation-profile/default"
        )
        self.s3_bucket: str = os.getenv("S3_BUCKET", "")
        self.project_arn: str = os.getenv(
            "PROJECT_ARN",
            "arn:aws:bedrock:us-east-1:123456789012:project/default"
        )
        self.host: str = os.getenv("HOST", "0.0.0.0")
        self.port: int = int(os.getenv("PORT", "8080"))


settings = Settings()
