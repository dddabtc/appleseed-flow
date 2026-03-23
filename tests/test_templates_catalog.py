from pathlib import Path
import yaml


def test_templates_exist_and_parse():
    template_dir = Path('templates')
    files = sorted(template_dir.glob('*.yaml'))
    assert len(files) >= 6
    for path in files:
        data = yaml.safe_load(path.read_text())
        assert 'template' in data
        assert 'id' in data['template']
        assert 'description' in data['template']
