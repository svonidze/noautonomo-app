"""Build the core toolkit independently of any optional frontend artifacts."""
from pathlib import Path
import shutil
from setuptools import setup
from setuptools.command.build_py import build_py

class BuildCore(build_py):
    def run(self):
        output = Path(self.build_lib) / "autonomo_taxes/web_ui"
        if output.resolve().is_relative_to((Path(__file__).parent / "src").resolve()):
            raise RuntimeError("build_lib must not overwrite source")
        if output.exists():
            shutil.rmtree(output)
        super().run()
        # Ship the same public inputs used by the explicit calendar import command.
        references = Path(__file__).resolve().parents[1] / "reference/tax-calendars"
        target = output.parent / "tax_calendars"
        if target.exists():
            shutil.rmtree(target)
        if references.is_dir():
            target.mkdir(parents=True)
            for path in references.glob("[0-9][0-9][0-9][0-9].json"):
                shutil.copyfile(path, target / path.name)

setup(cmdclass={"build_py": BuildCore})
