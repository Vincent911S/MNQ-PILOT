"""Static safety and integration checks for the read-only visual desk."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class VisualFrontendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = (ROOT / 'dist' / 'index.html').read_text(encoding='utf-8')
        cls.script = (ROOT / 'dist' / 'desk.js').read_text(encoding='utf-8')
        cls.neurons = (ROOT / 'dist' / 'neuron-field.js').read_text(encoding='utf-8')
        cls.style = (ROOT / 'dist' / 'style.css').read_text(encoding='utf-8')

    def test_master_is_default_and_legacy_workspace_remains_available(self):
        self.assertIn('class="nav active" data-tab="master"', self.index)
        self.assertIn('<section id="master" class="tab active"', self.index)
        self.assertIn('data-tab="overview"', self.index)
        self.assertIn('<section id="overview" class="tab">', self.index)
        self.assertRegex(self.index, r'<script src="/desk\.js(?:\?v=[A-Za-z0-9_-]+)?" defer></script>')
        self.assertIn('<script src="/neuron-field.js" defer></script>', self.index)

    def test_new_desk_has_no_inline_handlers_or_unescaped_html_sink(self):
        master = self.index.split('<section id="master"', 1)[1].split(
            '<section id="overview"', 1)[0]
        self.assertIsNone(re.search(r'\son[a-z]+\s*=', master, re.IGNORECASE))
        self.assertNotIn('.innerHTML', self.script)
        self.assertNotRegex(self.index, r'<(?:script|link)[^>]+https?://')

    def test_desk_is_read_only_and_historical_state_is_separated(self):
        self.assertIn("fetch(`/api/visual-desk${query}`", self.script)
        self.assertIn("fetch('/api/desk-research'", self.script)
        self.assertIn("fetch('/api/supervision'", self.script)
        self.assertNotIn("method: 'POST'", self.script)
        self.assertIn('current paper state is not overlaid', self.script)
        self.assertIn("boundary: 'legacy_local_paper'", self.script)
        self.assertIn('shadow_decision_executed: false', self.script)

    def test_supervision_is_current_only_bounded_and_https_safe(self):
        self.assertIn("now - model.lastSupervisionFetch < 15000", self.script)
        self.assertIn("if (!masterVisible() || !supervisionIsLive())", self.script)
        self.assertIn("parsed.protocol === 'https:'", self.script)
        self.assertIn("!parsed.username && !parsed.password", self.script)
        self.assertIn('Current research context is separate from frame sentiment', self.index)
        self.assertIn('No automatic promotion or trading control', self.index)

    def test_event_pulse_requires_a_new_recorded_task(self):
        self.assertIn('Number(record.sequence) > model.lastSequence && record.task_id', self.script)
        self.assertIn('.desk-node.event-pulse{animation:neuron-label-pulse .9s ease-out 1}', self.style)
        self.assertIn("model.neuronField.flash(match[1], 'live'", self.script)
        self.assertNotIn('state.signals.push', self.script)

    def test_neuron_field_separates_decorative_motion_from_evidence(self):
        self.assertIn('id="desk-neuron-field"', self.index)
        self.assertIn('AMBIENT TOPOLOGY · DECORATIVE', self.index)
        self.assertIn('Continuous flowing particles are decorative; larger flashes represent attributed recorded evidence.', self.index)
        self.assertIn("flash(node,mode='live',key='')", self.neurons)
        self.assertIn('if(identity&&state.seen.has(identity))return false', self.neurons)
        self.assertIn('state.signals=state.signals.slice(-32)', self.neurons)
        self.assertIn('document.hidden', self.neurons)
        self.assertIn('setActive', self.neurons)
        self.assertIn('window.suspendMasterDesk', self.script)
        self.assertIn('selectFrame(model.selectedIndex + 1, false)', self.script)
        self.assertIn('(prefers-reduced-motion: reduce)', self.neurons)

    def test_activity_visuals_use_as_of_recorded_evidence(self):
        self.assertIn('id="desk-activity-matrix"', self.index)
        self.assertIn('id="desk-throughput-chart"', self.index)
        self.assertIn('function evidenceBuckets(records, maximum = 24)', self.script)
        self.assertIn('hasValue(record && record.sequence)', self.script)
        self.assertIn('function asOfFrames()', self.script)
        self.assertIn('function asOfRecords()', self.script)
        self.assertIn('model.selectedIndex >= 0 ? frames.slice(0, model.selectedIndex + 1) : []', self.script)
        self.assertIn('Number(record.sequence) <= cutoffSequence', self.script)
        self.assertIn("ctx.fillText('RECORDED VOLUME'", self.script)
        self.assertNotIn('setInterval(drawThroughput', self.script)

    def test_research_scope_is_visible(self):
        for field in ('contract_id', 'model_version', 'evaluation_mode', 'simulation_basis'):
            self.assertIn(field, self.script)
        self.assertIn('Walk-forward, out-of-sample validation, and alpha proof remain pending', self.index)

    def test_missing_numbers_remain_unavailable_instead_of_becoming_zero(self):
        self.assertGreaterEqual(self.script.count("if (!hasValue(value)) return '—';"), 2)
        self.assertIn('if (!hasValue(value)) return null;', self.script)
        self.assertIn("const winRate = hasValue(values.win_rate)", self.script)
        self.assertIn("filter(hasValue).map(Number)", self.script)


if __name__ == '__main__':
    unittest.main()
