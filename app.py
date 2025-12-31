import json
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, jsonify, g
import re
from datetime import datetime
from flask_caching import Cache

app = Flask(__name__)

# Cache ayarlarını yapılandır
cache = Cache(app, config={'CACHE_TYPE': 'SimpleCache'})  # CACHE_TYPE ayarlandı

def get_db():
    """Veritabanı bağlantısını sağlar ve veritabanı nesnesini global alanda tutar."""
    if 'db' not in g:
        g.db = sqlite3.connect('vocabulary.db', detect_types=sqlite3.PARSE_DECLTYPES)
        g.db.row_factory = sqlite3.Row  # Satırları sözlük formatında döndürür
    return g.db

@app.teardown_appcontext
def close_db(error):
    """Veritabanı bağlantısını kapatır."""
    db = g.pop('db', None)
    if db is not None:
        db.close()

def extract_word_from_url(url):
    """Oxford Dictionary URL'inden kelimeyi çıkarır."""
    match = re.search(r'definition/english/([^/_#]+)(?:_\d+)?', url)
    if match:
        return match.group(1)
    return None

def init_db():
    """Veritabanını başlatır, tabloları oluşturur."""
    with app.app_context():
        conn = get_db()
        c = conn.cursor()
        try:
            c.execute('''CREATE TABLE IF NOT EXISTS words
                         (id INTEGER PRIMARY KEY AUTOINCREMENT,
                          word TEXT UNIQUE,
                          url TEXT,
                          is_learned BOOLEAN DEFAULT 0,
                          learned_date TIMESTAMP)''')
        except sqlite3.Error as e:
            print(f"Veritabanı hatası: {e}")
        finally:
            conn.commit()

def add_words_from_json(json_file):
    """JSON dosyasından kelimeleri alır ve veritabanına ekler."""
    try:
        with open(json_file, 'r', encoding='utf-8') as file:
            url_list = json.load(file)
        
        with app.app_context():
            conn = get_db()
            c = conn.cursor()
            
            added_count = 0
            error_count = 0
            
            for item in url_list:
                if isinstance(item, dict) and 'url' in item:
                    url = item['url']
                    word = extract_word_from_url(url)
                    
                    if word:
                        try:
                            c.execute('INSERT OR IGNORE INTO words (word, url) VALUES (?, ?)',
                                    (word, url))
                            if c.rowcount > 0:
                                added_count += 1
                        except sqlite3.IntegrityError:
                            error_count += 1
                    else:
                        print(f"Kelime çıkarılamadı: {url}")
                        error_count += 1
            
            conn.commit()
        
    except json.JSONDecodeError:
        print("JSON dosyası okunamadı. Dosya formatını kontrol edin.")
    except FileNotFoundError:
        print(f"'{json_file}' dosyası bulunamadı!")
    except Exception as e:
        print(f"Beklenmeyen hata: {e}")

@app.route('/')
def index():
    """Ana sayfa, kelimeleri görüntüler."""
    conn = get_db()
    c = conn.cursor()
    
    # Öğrenilmemiş kelimeleri al
    c.execute('SELECT id, word, url FROM words WHERE is_learned = 0 ORDER BY word')
    not_learned = c.fetchall()
    
    # Öğrenilmiş kelimeleri al
    c.execute('SELECT id, word, url, learned_date FROM words WHERE is_learned = 1 ORDER BY learned_date DESC')
    learned = c.fetchall()
    
    # Toplam kelime sayısı
    c.execute('SELECT COUNT(*) FROM words')
    total_words = c.fetchone()[0]
    
    # Öğrenilmiş kelime sayısı
    c.execute('SELECT COUNT(*) FROM words WHERE is_learned = 1')
    learned_count = c.fetchone()[0]
    
    # Öğrenme ilerlemesi
    learning_progress = (learned_count / total_words * 100) if total_words > 0 else 0
    
    return render_template('index.html', 
                         not_learned=not_learned,
                         learned=learned,
                         total_words=total_words,
                         learned_count=learned_count,
                         learning_progress=learning_progress)

@app.route('/mark_learned/<int:word_id>')
def mark_learned(word_id):
    """Kelimeyi öğrenilmiş olarak işaretler."""
    conn = get_db()
    c = conn.cursor()
    try:
        c.execute('UPDATE words SET is_learned = 1, learned_date = ? WHERE id = ?',
                 (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), word_id))
        conn.commit()
    except sqlite3.Error as e:
        print(f"Veritabanı güncelleme hatası: {e}")
    return redirect(url_for('index'))

@app.route('/mark_not_learned/<int:word_id>')
def mark_not_learned(word_id):
    """Kelimeyi öğrenilmemiş olarak işaretler."""
    conn = get_db()
    c = conn.cursor()
    try:
        c.execute('UPDATE words SET is_learned = 0, learned_date = NULL WHERE id = ?',
                 (word_id,))
        conn.commit()
    except sqlite3.Error as e:
        print(f"Veritabanı güncelleme hatası: {e}")
    return redirect(url_for('index'))

@app.route('/word/<int:word_id>')
def word_detail(word_id):
    """Kelime detayını görüntüler."""
    conn = get_db()
    c = conn.cursor()
    
    c.execute('SELECT word, url, learned_date FROM words WHERE id = ?', (word_id,))
    word = c.fetchone()
    
    if word:
        return render_template('word_detail.html', word=word)
    else:
        return "Kelime bulunamadı", 404

@cache.cached(timeout=60, query_string=True)
@app.route('/search', methods=['GET'])
def search():
    """Kelime arama işlevi."""
    query = request.args.get('query', '')
    conn = get_db()
    c = conn.cursor()
    
    # Öğrenilmemiş kelimeleri arama
    c.execute('SELECT id, word, url FROM words WHERE word LIKE ? AND is_learned = 0', ('%' + query + '%',))
    not_learned = c.fetchall()
    
    # Öğrenilmiş kelimeleri arama
    c.execute('SELECT id, word, url, learned_date FROM words WHERE word LIKE ? AND is_learned = 1', ('%' + query + '%',))
    learned = c.fetchall()
    
    return render_template('index.html', 
                           not_learned=not_learned,
                           learned=learned,
                           total_words=len(not_learned) + len(learned),
                           learned_count=len(learned),
                           learning_progress=(len(learned) / (len(not_learned) + len(learned)) * 100) if (len(not_learned) + len(learned)) > 0 else 0)

if __name__ == '__main__':
    with app.app_context():
        init_db()
        add_words_from_json('urls.json')  # Kelimeleri JSON'dan ekleyin
    app.run(debug=False)