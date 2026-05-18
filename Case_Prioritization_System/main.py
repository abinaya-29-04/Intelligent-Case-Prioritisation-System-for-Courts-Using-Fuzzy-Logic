from flask import Flask, render_template, request, redirect, url_for
import os
from parser_module import parse_case_file
from fuzzy_engine import prioritize_cases, set_rules, compute_priority
import fuzzy_engine
import json
import io
import csv
from flask import send_file, make_response
from werkzeug.utils import secure_filename
import logging
from datetime import datetime
try:
    from fpdf2 import FPDF
except Exception:
    FPDF = None

BASE_DIR = os.path.dirname(__file__)
UPLOADS_DIR = os.path.join(BASE_DIR, 'uploads')
os.makedirs(UPLOADS_DIR, exist_ok=True)

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOADS_DIR
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# basic logging for debugging runtime errors
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# simple session login
app.config['SECRET_KEY'] = os.environ.get('CP_SECRET') or 'replace_this_with_secure_key'
LOGIN_PASSWORD = 'secure123'

# store last ranked list so exports use the last processed results
LAST_RANKED = []

LOGIN_USER = 'user'

from functools import wraps
from flask import session
from urllib.parse import quote


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get('logged_in'):
            # build a safe login URL with next as query parameter
            return redirect(url_for('login') + '?next=' + quote(request.path))
        return fn(*args, **kwargs)
    return wrapper


@app.route('/')
@login_required
def home():
    return render_template('landing.html')


@app.route('/dashboard')
@login_required
def dashboard():
    # Show current session uploads only
    files = session.get('recent_uploads', [])
    return render_template('index.html', files=files)


@app.route('/file_info')
@login_required
def file_info():
    # return JSON details for a single uploaded file
    from flask import jsonify
    fname = request.args.get('filename')
    if not fname:
        return jsonify({'error': 'missing filename'}), 400
    # try to find in last ranked
    for item in LAST_RANKED:
        if item.get('filename') == fname:
            return jsonify({'filename': fname, 'priority': item.get('priority'), 'category': item.get('category_label'), 'text': item.get('text', ''), 'features': item.get('features', {})})
    # otherwise parse file on demand
    path = os.path.join(app.config['UPLOAD_FOLDER'], fname)
    if not os.path.isfile(path):
        return jsonify({'error': 'file not found'}), 404
    try:
        text, features = parse_case_file(path)
        pr, expl = prioritize_cases([{'filename': fname, 'text': text, 'features': features}])[0].get('priority'), {}
    except Exception:
        text = ''
        features = {}
        pr = None
    return jsonify({'filename': fname, 'priority': pr, 'category': None, 'text': text, 'features': features})


@app.route('/compute', methods=['POST'])
@login_required
def compute():
    # compute a priority from posted form/json values
    data = request.get_json() or request.form
    try:
        features = {
            'severity': float(data.get('severity', 4.0)),
            'age': float(data.get('age', 40.0)),
            'public_importance': float(data.get('public_importance', 3.0)),
            'adjournments': float(data.get('adjournments', 0.0)),
            'sensitivity': float(data.get('sensitivity', 3.0)),
        }
    except Exception:
        return {'error': 'invalid input'}, 400

    score, explanation = compute_priority(features)

    # map score to category using fuzzy_engine CONFIG mapping
    mapping = fuzzy_engine.CONFIG.get('labels')
    if mapping:
        vals = {lab.get('id'): float(lab.get('value', 50.0)) for lab in mapping}
        low_v = float(list(vals.values())[0]) if vals else 20.0
        # fallback thresholds
        low_v = float(vals.get('low', 20.0)) if 'low' in vals else low_v
        med_v = float(vals.get('med', 50.0)) if 'med' in vals else 50.0
        high_v = float(vals.get('high', 85.0)) if 'high' in vals else 85.0
    else:
        om = fuzzy_engine.CONFIG.get('output_mapping', {'low':20.0,'med':50.0,'high':85.0})
        low_v = float(om.get('low',20.0)); med_v = float(om.get('med',50.0)); high_v = float(om.get('high',85.0))

    t1 = (low_v + med_v) / 2.0
    t2 = (med_v + high_v) / 2.0
    if score <= t1:
        cat = 'Low'
    elif score <= t2:
        cat = 'Med'
    else:
        cat = 'High'

    return {'priority': round(score,2), 'category': cat, 'explanation': explanation}


@app.route('/stats')
@login_required
def stats():
    # return basic distribution counts from LAST_RANKED
    from flask import jsonify
    counts = {'High':0,'Med':0,'Low':0}
    for it in LAST_RANKED:
        lab = it.get('category_label') or ''
        counts.setdefault(lab,0)
        counts[lab] = counts.get(lab,0) + 1
    return jsonify(counts)


@app.route('/add_case', methods=['GET', 'POST'])
@login_required
def add_case():
    from flask import render_template
    if request.method == 'POST':
        # accept form data and create a manual case entry
        try:
            features = {
                'severity': float(request.form.get('severity', 4.0)),
                'age': float(request.form.get('age', 40.0)),
                'public_importance': float(request.form.get('public_importance', 3.0)),
                'adjournments': float(request.form.get('adjournments', 0.0)),
                'sensitivity': float(request.form.get('sensitivity', 3.0)),
            }
        except Exception:
            return redirect(url_for('add_case'))

        # create a manual filename
        idx = sum(1 for _ in LAST_RANKED) + 1
        fname = f"manual_case_{idx}.txt"
        pr, expl = compute_priority(features)
        item = {'filename': fname, 'text': request.form.get('notes',''), 'features': features, 'priority': round(pr,2), 'explanation': expl}
        # insert at front
        LAST_RANKED.insert(0, item)
        return redirect(url_for('case_list'))
    return render_template('add_case.html')


@app.route('/case_list')
@login_required
def case_list():
    from flask import render_template
    return render_template('case_list.html', cases=LAST_RANKED)


@app.route('/reports')
@login_required
def reports():
    from flask import render_template
    # simple reports page that links to rules
    return render_template('reports.html')


@app.route('/process', methods=['GET'])
@login_required
def process_all():
    # Process CURRENT session uploads ONLY (recent_uploads)
    cases = []
    recent = session.get('recent_uploads')
    if not recent or not recent:
        return redirect(url_for('dashboard'))

    for filename in recent:
        path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        if os.path.isfile(path):
            try:
                text, features = parse_case_file(path)
                cases.append({'filename': filename, 'text': text, 'features': features})
            except Exception as e:
                logger.exception('Error parsing uploaded file %s', path)
                return f"Error parsing file {filename}: {e}", 500

    ranked = prioritize_cases(cases)
    global LAST_RANKED
    LAST_RANKED = ranked
    session.pop('recent_uploads', None)

    # build grouped structure using fuzzy_engine config labels
    labels = fuzzy_engine.CONFIG.get('labels') or []
    groups = {lab.get('id'): [] for lab in labels} if labels else {'high': [], 'med': [], 'low': []}
    for item in ranked:
        lab = item.get('category_label', None)
        found = None
        for labdef in labels:
            if labdef.get('name') == lab or labdef.get('id') == (lab or '').lower():
                found = labdef.get('id')
                break
        if not found:
            found = (lab or '').lower()
        groups.setdefault(found, []).append(item)

    return render_template('results.html', ranked=ranked, grouped=groups, labels=labels)

@app.route('/process_ajax', methods=['GET'])

@login_required
def process_ajax():
    # Disable AJAX - force full page navigation
    return redirect(url_for('process'))


@app.route('/upload', methods=['POST'])
@login_required
def upload():
    files = request.files.getlist('casefile')
    if not files:
        return redirect(url_for('dashboard'))
    saved = []
    for f in files:
        if f and f.filename:
            fname = secure_filename(f.filename)
            if not fname:
                continue
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], fname)
            try:
                f.save(save_path)
                saved.append(fname)
            except Exception as e:
                logger.exception('Failed to save uploaded file %s', fname)
                return f"Failed to save file {fname}: {e}", 500
    session['recent_uploads'] = saved
    return redirect(url_for('dashboard'))


@app.route('/clear_recent_uploads', methods=['POST'])
@login_required
def clear_recent_uploads():
    session.pop('recent_uploads', None)
    return ('', 204)


@app.route('/process_upload/<path:filename>')
@login_required
def process_upload(filename):
    path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not os.path.isfile(path):
        return redirect(url_for('dashboard'))
    try:
        text, features = parse_case_file(path)
        ranked = prioritize_cases([{'filename': filename, 'text': text, 'features': features}])
    except Exception as e:
        logger.exception('Error processing single upload %s', path)
        return f"Error processing file {filename}: {e}", 500
    global LAST_RANKED
    LAST_RANKED = ranked
    labels = fuzzy_engine.CONFIG.get('labels') or []
    groups = {lab.get('id'): [] for lab in labels} if labels else {'high': [], 'med': [], 'low': []}
    for item in ranked:
        lab = item.get('category_label', None)
        found = None
        for labdef in labels:
            if labdef.get('name') == lab or labdef.get('id') == (lab or '').lower():
                found = labdef.get('id')
                break
        if not found:
            found = (lab or '').lower()
        groups.setdefault(found, []).append(item)

    return render_template('dashboard.html', ranked=ranked, grouped=groups, labels=labels)


@app.route('/export/csv')
def export_csv():
    global LAST_RANKED
    ranked = LAST_RANKED
    if not ranked:
        cases = []
        for filename in os.listdir(app.config['UPLOAD_FOLDER']):
            path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            if os.path.isfile(path):
                try:
                    text, features = parse_case_file(path)
                    cases.append({'filename': filename, 'text': text, 'features': features})
                except Exception as e:
                    logger.exception('Error parsing file for CSV export %s', path)
                    continue
        ranked = prioritize_cases(cases)

    si = io.StringIO()
    writer = csv.writer(si)
    writer.writerow(['overall_rank', 'category_rank', 'category_label', 'filename', 'priority', 'severity', 'age', 'public_importance', 'adjournments', 'sensitivity'])
    for i, it in enumerate(ranked, start=1):
        writer.writerow([i, it.get('category_rank_str', ''), it.get('category_label', ''), it.get('filename', ''), it.get('priority', ''), it['features'].get('severity',''), it['features'].get('age',''), it['features'].get('public_importance',''), it['features'].get('adjournments',''), it['features'].get('sensitivity','')])
    output = make_response(si.getvalue())
    output.headers['Content-Disposition'] = 'attachment; filename=prioritized_cases.csv'
    output.headers['Content-Type'] = 'text/csv'
    return output


@app.route('/export/pdf')
def export_pdf():
    global LAST_RANKED
    ranked = LAST_RANKED
    if not ranked:
        cases = []
        for filename in os.listdir(app.config['UPLOAD_FOLDER']):
            path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            if os.path.isfile(path):
                try:
                    text, features = parse_case_file(path)
                    cases.append({'filename': filename, 'text': text, 'features': features})
                except Exception:
                    logger.exception('Error parsing file for PDF export %s', path)
                    continue
        ranked = prioritize_cases(cases)

    if FPDF is None:
        return "PDF generation library not installed", 500

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font('Arial', 'B', 14)
    pdf.cell(0, 8, 'Prioritized Cases', ln=1)
    pdf.ln(4)
    pdf.set_font('Arial', '', 11)
    for i, it in enumerate(ranked, start=1):
        pdf.set_font('Arial', 'B', 11)
        pdf.cell(0, 6, f"{i}. {it.get('category_rank_str', '')} - {it.get('filename')}", ln=1)
        pdf.set_font('Arial', '', 10)
        pdf.cell(0, 5, f"Priority: {it.get('priority')}", ln=1)
        feat = it.get('features', {})
        pdf.multi_cell(0, 5, f"Severity: {feat.get('severity')} | Age: {feat.get('age')} | Public: {feat.get('public_importance')} | Adjournments: {feat.get('adjournments')} | Sensitivity: {feat.get('sensitivity')}")
        pdf.ln(2)

    bio = io.BytesIO()
    bio.write(pdf.output(dest='S').encode('latin-1'))
    bio.seek(0)
    return send_file(bio, mimetype='application/pdf', as_attachment=True, download_name='prioritized_cases.pdf')


@app.route('/rules', methods=['GET', 'POST'])
@login_required
def rules():
    rules_path = os.path.join(BASE_DIR, 'rules.json')
    if request.method == 'POST':
        data = request.form.get('rules', '')
        try:
            parsed = json.loads(data)
            with open(rules_path, 'w', encoding='utf-8') as f:
                json.dump(parsed, f, indent=2)
            # update runtime
            set_rules(parsed)
        except Exception as e:
            # ignore parse errors for now
            pass
    # read current
    if os.path.isfile(rules_path):
        with open(rules_path, 'r', encoding='utf-8') as f:
            current = f.read()
    else:
        # create default from fuzzy_engine
        current = json.dumps({"output_mapping": {"low": 20.0, "med": 50.0, "high": 85.0}, "weights": {"adj_high_to_high": 0.6, "both_weight": 1.0}, "default_priority": 40.0}, indent=2)
    return render_template('rules.html', rules_json=current)


@app.route('/login', methods=['GET', 'POST'])
def login():
    # simple password-based login for demo
    next_url = request.args.get('next') or url_for('home')
    error = None
    if request.method == 'POST':
        user = request.form.get('username', '')
        pwd = request.form.get('password', '')
        if user == LOGIN_USER and pwd == LOGIN_PASSWORD:
            session['logged_in'] = True
            session['user'] = user
            return redirect(next_url)
        else:
            error = 'Invalid username or password'
    return render_template('login.html', error=error)


@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('home'))


@app.route('/clear_uploads', methods=['POST'])
@login_required
def clear_uploads():
    # remove all files in the uploads folder
    folder = app.config['UPLOAD_FOLDER']
    removed = 0
    for fname in os.listdir(folder):
        path = os.path.join(folder, fname)
        try:
            if os.path.isfile(path):
                os.remove(path)
                removed += 1
        except Exception:
            pass
    global LAST_RANKED
    LAST_RANKED = []
    session.pop('recent_uploads', None)
    return redirect(url_for('home'))


if __name__ == '__main__':
    app.run(debug=True, port=5000)
