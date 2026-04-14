from setuptools import setup, find_packages

setup(
    name="airgrab",
    version="1.0.0",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        "click>=8.0",
        "requests>=2.28",
        "rich>=13.0",
    ],
    entry_points={
        "console_scripts": [
            "airgrab=airgrab.cli:main",
        ],
    },
)
