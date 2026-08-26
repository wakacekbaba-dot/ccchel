import requests
import json
import time
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
import asyncio
import threading
from queue import Queue
import logging

# Logging ayarları
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Bot ayarları
BOT_TOKEN = "7750683180:AAFTvLFYip0yPYSVeEDiBj2wB6Hy5-E2Yis"
API_URL = "https://apiservice.shop/pu"
API_KEY = "apis_7Nnwm68kypxX3z0mPMdlo7Q1"

# Global değişkenler
user_gateways = {}  # Kullanıcı bazlı gateway seçimi
check_queue = Queue()
results_cache = {}

class CCCheckerBot:
    def __init__(self):
        self.gateways = [
            'gate_auth',
            'gate_puan',
            'gate_preauth',
            'gate_refund',
            'gate_3d',
            'gate_charge'
        ]
        
    def check_card(self, card_data, gateway="gate_auth"):
        """Kart kontrolü yap"""
        try:
            # API'ye istek at
            params = {
                'api': API_KEY,
                'card': card_data
            }
            
            # Gateway bilgisini ekle (API destekliyorsa)
            if gateway and gateway != 'gate_auth':
                params['gateway'] = gateway
            
            headers = {
                'User-Agent': 'Mozilla/5.0',
                'Accept': 'application/json'
            }
            
            response = requests.get(
                API_URL,
                params=params,
                headers=headers,
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                return self.process_response(data)
            else:
                return {
                    "success": False,
                    "error": f"HTTP {response.status_code}",
                    "raw_response": response.text[:200]
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def process_response(self, data):
        """API'den gelen yanıtı işle"""
        try:
            # Farklı API yanıt formatlarını kontrol et
            if isinstance(data, str):
                data = json.loads(data)
            
            # Kart bilgisini al
            card_info = data.get('card', '').split('|')
            card_number = card_info[0] if len(card_info) > 0 else "N/A"
            expiry = f"{card_info[1]}/{card_info[2]}" if len(card_info) > 2 else "N/A"
            cvv = card_info[3] if len(card_info) > 3 else "N/A"
            
            # Sonucu belirle
            result_text = data.get('result', '')
            if 'Approved' in result_text or 'approved' in result_text.lower():
                status = "✅ APPROVED"
                emoji = "✅"
            elif 'Declined' in result_text or 'declined' in result_text.lower():
                status = "❌ DECLINED"
                emoji = "❌"
            else:
                status = "⚠️ UNKNOWN"
                emoji = "⚠️"
            
            # Mesajı temizle
            if '->' in result_text:
                message = result_text.split('->')[-1].strip()
            else:
                message = result_text
            
            # Kullanıcı bilgileri
            user_info = data.get('user_info', {})
            
            return {
                "success": True,
                "card_number": card_number,
                "expiry": expiry,
                "cvv": cvv,
                "gateway": data.get('gateway', 'N/A'),
                "status": status,
                "emoji": emoji,
                "message": message,
                "refunded": data.get('refunded', False),
                "rank": user_info.get('rank', 'N/A'),
                "remaining": user_info.get('remaining', 'N/A'),
                "used": user_info.get('used', 'N/A'),
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Yanıt işleme hatası: {str(e)}",
                "raw_data": str(data)[:200]
            }
    
    def format_result_message(self, result):
        """Sonucu güzel bir mesaj formatına dönüştür"""
        if not result.get('success'):
            return f"❌ Hata oluştu!\n\n{result.get('error', 'Bilinmeyen hata')}"
        
        message = f"""
{result['emoji']} <b>KART KONTROL SONUCU</b> {result['emoji']}

<b>💳 Kart Bilgileri:</b>
├─ Numara: <code>{result['card_number']}</code>
├─ SKT: <code>{result['expiry']}</code>
├─ CVV: <code>{result['cvv']}</code>
└─ Gateway: <code>{result['gateway']}</code>

<b>📊 Durum:</b>
└─ {result['status']}

<b>💬 Mesaj:</b>
└─ {result['message']}

<b>👤 Kullanıcı Bilgileri:</b>
├─ Rank: <code>{result['rank']}</code>
├─ Kalan Hak: <code>{result['remaining']}</code>
├─ Kullanılan: <code>{result['used']}</code>
└─ Refunded: <code>{result['refunded']}</code>

<b>🕐 Zaman:</b> {result['timestamp']}
        """
        return message

# Bot komutları
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Başlangıç komutu"""
    user = update.effective_user
    user_id = update.effective_user.id
    
    # Varsayılan gateway ata
    if user_id not in user_gateways:
        user_gateways[user_id] = 'gate_auth'
    
    keyboard = [
        [InlineKeyboardButton("💳 Kart Kontrol", callback_data='check_card')],
        [InlineKeyboardButton("⚙️ Gateway Seç", callback_data='select_gateway')],
        [InlineKeyboardButton("📊 Durum", callback_data='status')],
        [InlineKeyboardButton("ℹ️ Yardım", callback_data='help')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    welcome_text = f"""
<b>🤖 CC CHECKER BOT</b>

Hoş geldiniz <b>{user.first_name}</b>!

Bu bot ile kart kontrolü yapabilirsiniz.

<b>📝 Kullanım:</b>
• <code>/check 4165490209538350|01|29|228</code>
• Veya menüden seçim yapın

<b>⚙️ Aktif Gateway:</b> <code>{user_gateways.get(user_id, 'gate_auth')}</code>

<b>🔑 API:</b> <code>{'*' * 20}</code>
    """
    
    await update.message.reply_text(
        welcome_text,
        reply_markup=reply_markup,
        parse_mode='HTML'
    )

async def check_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Kart kontrol komutu"""
    user_id = update.effective_user.id
    
    if not context.args:
        await update.message.reply_text(
            "⚠️ <b>Hatalı kullanım!</b>\n\n"
            "Doğru format:\n"
            "<code>/check 4165490209538350|01|29|228</code>",
            parse_mode='HTML'
        )
        return
    
    card_data = context.args[0]
    
    # Format kontrolü
    if '|' not in card_data or len(card_data.split('|')) != 4:
        await update.message.reply_text(
            "❌ <b>Geçersiz kart formatı!</b>\n\n"
            "Format: <code>numara|ay|yıl|cvv</code>\n"
            "Örnek: <code>4165490209538350|01|29|228</code>",
            parse_mode='HTML'
        )
        return
    
    # Kontrol mesajı gönder
    processing_msg = await update.message.reply_text(
        "⏳ <b>Kart kontrol ediliyor...</b>\n\n"
        f"<b>Kart:</b> <code>{card_data.split('|')[0]}</code>\n"
        f"<b>Gateway:</b> <code>{user_gateways.get(user_id, 'gate_auth')}</code>",
        parse_mode='HTML'
    )
    
    # Bot instance'ını al
    bot_checker = context.bot_data.get('checker')
    if not bot_checker:
        bot_checker = CCCheckerBot()
        context.bot_data['checker'] = bot_checker
    
    # Kartı kontrol et (async olmayan işlemi thread'de yap)
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None,
        bot_checker.check_card,
        card_data,
        user_gateways.get(user_id, 'gate_auth')
    )
    
    # Sonucu formatla ve gönder
    formatted_message = bot_checker.format_result_message(result)
    
    # İşlem mesajını sil
    await processing_msg.delete()
    
    # Sonucu gönder
    await update.message.reply_text(
        formatted_message,
        parse_mode='HTML'
    )

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Buton callback'leri"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    callback_data = query.data
    
    if callback_data == 'check_card':
        await query.message.reply_text(
            "💳 <b>Kart Kontrol</b>\n\n"
            "Kart bilgisini gönderin:\n"
            "<code>4165490209538350|01|29|228</code>\n\n"
            "Veya komut kullanın:\n"
            "<code>/check 4165490209538350|01|29|228</code>",
            parse_mode='HTML'
        )
    
    elif callback_data == 'select_gateway':
        keyboard = []
        gateways = ['gate_auth', 'gate_puan', 'gate_preauth', 'gate_refund', 'gate_3d']
        
        for gateway in gateways:
            current = " ✅" if user_gateways.get(user_id) == gateway else ""
            keyboard.append([InlineKeyboardButton(f"{gateway}{current}", callback_data=f'gateway_{gateway}')])
        
        keyboard.append([InlineKeyboardButton("🔙 Geri", callback_data='back')])
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.message.reply_text(
            "⚙️ <b>Gateway Seçimi</b>\n\n"
            f"Aktif Gateway: <code>{user_gateways.get(user_id, 'gate_auth')}</code>",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif callback_data.startswith('gateway_'):
        selected_gateway = callback_data.replace('gateway_', '')
        user_gateways[user_id] = selected_gateway
        
        await query.message.reply_text(
            f"✅ <b>Gateway değiştirildi!</b>\n\n"
            f"Yeni Gateway: <code>{selected_gateway}</code>",
            parse_mode='HTML'
        )
    
    elif callback_data == 'status':
        await query.message.reply_text(
            f"📊 <b>BOT DURUMU</b>\n\n"
            f"• Bot: <code>Aktif</code>\n"
            f"• API: <code>Bağlı</code>\n"
            f"• Gateway: <code>{user_gateways.get(user_id, 'gate_auth')}</code>\n"
            f"• Kullanıcı: <code>{query.from_user.username or 'Yok'}</code>\n"
            f"• ID: <code>{user_id}</code>",
            parse_mode='HTML'
        )
    
    elif callback_data == 'help':
        await query.message.reply_text(
            "ℹ️ <b>YARDIM</b>\n\n"
            "<b>Komutlar:</b>\n"
            "• <code>/start</code> - Botu başlat\n"
            "• <code>/check [kart]</code> - Kart kontrol et\n"
            "• <code>/gateway</code> - Gateway değiştir\n"
            "• <code>/status</code> - Durum göster\n\n"
            "<b>Kart Formatı:</b>\n"
            "<code>numara|ay|yıl|cvv</code>\n\n"
            "<b>Örnek:</b>\n"
            "<code>4165490209538350|01|29|228</code>",
            parse_mode='HTML'
        )
    
    elif callback_data == 'back':
        keyboard = [
            [InlineKeyboardButton("💳 Kart Kontrol", callback_data='check_card')],
            [InlineKeyboardButton("⚙️ Gateway Seç", callback_data='select_gateway')],
            [InlineKeyboardButton("📊 Durum", callback_data='status')],
            [InlineKeyboardButton("ℹ️ Yardım", callback_data='help')]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.message.reply_text(
            "🔙 <b>Ana Menü</b>",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )

async def gateway_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Gateway değiştirme komutu"""
    user_id = update.effective_user.id
    
    if not context.args:
        gateways_list = "\n".join([f"• <code>{g}</code>" for g in ['gate_auth', 'gate_puan', 'gate_preauth', 'gate_refund']])
        await update.message.reply_text(
            f"⚙️ <b>Gateway Seçimi</b>\n\n"
            f"Kullanılabilir gateway'ler:\n{gateways_list}\n\n"
            f"Kullanım: <code>/gateway gate_puan</code>",
            parse_mode='HTML'
        )
        return
    
    new_gateway = context.args[0]
    valid_gateways = ['gate_auth', 'gate_puan', 'gate_preauth', 'gate_refund', 'gate_3d']
    
    if new_gateway in valid_gateways:
        user_gateways[user_id] = new_gateway
        await update.message.reply_text(
            f"✅ Gateway değiştirildi: <code>{new_gateway}</code>",
            parse_mode='HTML'
        )
    else:
        await update.message.reply_text(
            f"❌ Geçersiz gateway! Geçerli olanlar:\n"
            f"{', '.join(valid_gateways)}",
            parse_mode='HTML'
        )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Gelen mesajları işle"""
    user_id = update.effective_user.id
    text = update.message.text
    
    # Kart formatını kontrol et
    if '|' in text and len(text.split('|')) == 4:
        # Kart kontrolü yap
        processing_msg = await update.message.reply_text(
            "⏳ <b>Kart kontrol ediliyor...</b>",
            parse_mode='HTML'
        )
        
        bot_checker = context.bot_data.get('checker')
        if not bot_checker:
            bot_checker = CCCheckerBot()
            context.bot_data['checker'] = bot_checker
        
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            bot_checker.check_card,
            text,
            user_gateways.get(user_id, 'gate_auth')
        )
        
        formatted_message = bot_checker.format_result_message(result)
        
        await processing_msg.delete()
        await update.message.reply_text(
            formatted_message,
            parse_mode='HTML'
        )
    else:
        await update.message.reply_text(
            "💡 Kart kontrolü için kart bilgisini gönderin:\n"
            "<code>4165490209538350|01|29|228</code>\n\n"
            "Veya /help yazın",
            parse_mode='HTML'
        )

async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Durum komutu"""
    user_id = update.effective_user.id
    
    await update.message.reply_text(
        f"📊 <b>BOT DURUMU</b>\n\n"
        f"• Bot: <code>Aktif</code>\n"
        f"• API: <code>Bağlı</code>\n"
        f"• Gateway: <code>{user_gateways.get(user_id, 'gate_auth')}</code>\n"
        f"• Kullanıcı: <code>{update.effective_user.username or 'Yok'}</code>\n"
        f"• ID: <code>{user_id}</code>",
        parse_mode='HTML'
    )

def main():
    """Ana fonksiyon"""
    print("🤖 Telegram CC Checker Bot başlatılıyor...")
    print(f"🔑 API URL: {API_URL}")
    print(f"⚙️ API Key: {API_KEY[:10]}...")
    
    # Bot checker instance'ı oluştur
    checker = CCCheckerBot()
    
    # Application oluştur
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Checker'ı bot_data'ya ekle
    application.bot_data['checker'] = checker
    
    # Komut handler'ları ekle
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("check", check_command))
    application.add_handler(CommandHandler("gateway", gateway_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("help", start))
    
    # Callback handler ekle
    application.add_handler(CallbackQueryHandler(button_callback))
    
    # Mesaj handler ekle
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Botu başlat
    print("✅ Bot başlatıldı! Telegram'da /start yazın.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
