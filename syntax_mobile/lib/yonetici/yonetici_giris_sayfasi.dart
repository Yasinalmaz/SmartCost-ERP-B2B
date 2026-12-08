import 'package:flutter/material.dart';

import '../api.dart';
import '../tema.dart';

// Yönetim paneli girişi müşteri portalından görsel olarak da ayrıdır: koyu tema, tek kart, kayıt seçeneği yok.
const Color _koyuZemin = Color(0xFF0B1220);
const Color _koyuKart = Color(0xFF131C2E);
const Color _koyuAlan = Color(0xFF0F1828);
const Color _koyuCizgi = Color(0xFF26324A);
const Color _acikMetin = Color(0xFFE5E7EB);
const Color _soluk = Color(0xFF94A3B8);

/// Yönetim paneli girişi (http://localhost:5000/#/yonetim). Yalnızca yönetici hesapları kabul edilir.
class YoneticiGirisSayfasi extends StatefulWidget {
  const YoneticiGirisSayfasi({super.key});

  @override
  State<YoneticiGirisSayfasi> createState() => _YoneticiGirisSayfasiState();
}

class _YoneticiGirisSayfasiState extends State<YoneticiGirisSayfasi> {
  final _form = GlobalKey<FormState>();
  final _eposta = TextEditingController();
  final _sifre = TextEditingController();
  bool _sifreGizli = true;
  bool _bekliyor = false;
  String? _hata;
  bool _kilitli = false;

  @override
  void dispose() {
    _eposta.dispose();
    _sifre.dispose();
    super.dispose();
  }

  Future<void> _gonder() async {
    if (!_form.currentState!.validate()) return;
    setState(() {
      _bekliyor = true;
      _hata = null;
    });
    try {
      await Api.girisYap(_eposta.text.trim(), _sifre.text, yonetici: true);
    } on ApiHata catch (e) {
      if (mounted) {
        setState(() {
          _hata = e.mesaj;
          _kilitli = e.kod == 423;
        });
      }
    } finally {
      if (mounted) setState(() => _bekliyor = false);
    }
  }

  InputDecoration _alan(String etiket, IconData ikon, {Widget? sag}) {
    final kenar = OutlineInputBorder(
      borderRadius: BorderRadius.circular(10),
      borderSide: const BorderSide(color: _koyuCizgi),
    );
    return InputDecoration(
      labelText: etiket,
      labelStyle: const TextStyle(color: _soluk),
      floatingLabelStyle: const TextStyle(color: vurgu),
      prefixIcon: Icon(ikon, color: _soluk),
      suffixIcon: sag,
      filled: true,
      fillColor: _koyuAlan,
      border: kenar,
      enabledBorder: kenar,
      focusedBorder: kenar.copyWith(borderSide: const BorderSide(color: vurgu, width: 1.5)),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _koyuZemin,
      body: Container(
        decoration: const BoxDecoration(
          gradient: RadialGradient(
            center: Alignment(0, -0.6),
            radius: 1.3,
            colors: [Color(0xFF16233D), _koyuZemin],
          ),
        ),
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Column(children: [
                _kart(context),
                const SizedBox(height: 20),
                const Text('© 2026 SmartCost · Yönetim Paneli · Yetkisiz erişim denemeleri kayıt altına alınır',
                    textAlign: TextAlign.center, style: TextStyle(color: _soluk, fontSize: 12)),
              ]),
            ),
          ),
        ),
      ),
    );
  }

  Widget _kart(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(32, 32, 32, 24),
      decoration: BoxDecoration(
        color: _koyuKart,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: _koyuCizgi),
        boxShadow: const [BoxShadow(color: Color(0x66000000), blurRadius: 40, offset: Offset(0, 16))],
      ),
      child: Form(
        key: _form,
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Row(children: [
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(color: vurgu, borderRadius: BorderRadius.circular(12)),
              child: const Icon(Icons.admin_panel_settings, color: Colors.white),
            ),
            const SizedBox(width: 12),
            const Text('SmartCost', style: TextStyle(color: _acikMetin, fontSize: 20, fontWeight: FontWeight.w800)),
            const SizedBox(width: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(
                color: vurgu.withValues(alpha: 0.15),
                borderRadius: BorderRadius.circular(6),
                border: Border.all(color: vurgu.withValues(alpha: 0.5)),
              ),
              child: const Text('YÖNETİM',
                  style: TextStyle(color: vurgu, fontSize: 11, fontWeight: FontWeight.w700, letterSpacing: 1)),
            ),
          ]),
          const SizedBox(height: 28),
          const Text('Yetkili personel girişi',
              style: TextStyle(color: _acikMetin, fontSize: 24, fontWeight: FontWeight.w700)),
          const SizedBox(height: 6),
          const Text(
            'Bu sayfa yalnızca SmartCost yöneticileri içindir. Müşteri hesapları buradan giriş yapamaz.',
            style: TextStyle(color: _soluk, height: 1.4),
          ),
          const SizedBox(height: 24),
          if (_hata != null) ...[
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: kirmizi.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: kirmizi.withValues(alpha: 0.5)),
              ),
              child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Icon(_kilitli ? Icons.lock_clock : Icons.error_outline, color: const Color(0xFFF87171), size: 20),
                const SizedBox(width: 10),
                Expanded(child: Text(_hata!, style: const TextStyle(color: Color(0xFFFECACA)))),
              ]),
            ),
            const SizedBox(height: 16),
          ],
          TextFormField(
            controller: _eposta,
            keyboardType: TextInputType.emailAddress,
            style: const TextStyle(color: _acikMetin),
            cursorColor: vurgu,
            decoration: _alan('Yönetici e-postası', Icons.badge_outlined),
            validator: (v) => (v ?? '').contains('@') ? null : 'Geçerli bir e-posta girin',
          ),
          const SizedBox(height: 14),
          TextFormField(
            controller: _sifre,
            obscureText: _sifreGizli,
            style: const TextStyle(color: _acikMetin),
            cursorColor: vurgu,
            onFieldSubmitted: (_) => _gonder(),
            decoration: _alan(
              'Şifre',
              Icons.key_outlined,
              sag: IconButton(
                color: _soluk,
                icon: Icon(_sifreGizli ? Icons.visibility_outlined : Icons.visibility_off_outlined),
                onPressed: () => setState(() => _sifreGizli = !_sifreGizli),
              ),
            ),
            validator: (v) => (v ?? '').isEmpty ? 'Şifre gerekli' : null,
          ),
          const SizedBox(height: 22),
          FilledButton.icon(
            style: FilledButton.styleFrom(backgroundColor: vurgu, foregroundColor: Colors.white),
            onPressed: _bekliyor ? null : _gonder,
            icon: _bekliyor
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                : const Icon(Icons.lock_open),
            label: const Text('Panele Giriş Yap'),
          ),
          const SizedBox(height: 18),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(color: _koyuAlan, borderRadius: BorderRadius.circular(10)),
            child: const Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Icon(Icons.shield_outlined, color: _soluk, size: 18),
              SizedBox(width: 10),
              Expanded(
                child: Text(
                  'Güvenlik: Art arda 5 hatalı denemede giriş 15 dakika kilitlenir. '
                  'Hesap türü sunucuda da denetlenir.',
                  style: TextStyle(color: _soluk, fontSize: 12.5, height: 1.4),
                ),
              ),
            ]),
          ),
          const SizedBox(height: 8),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: _soluk),
            onPressed: () {
              _eposta.text = 'admin@smartcost.com';
              _sifre.text = 'admin123';
            },
            child: const Text('Demo yönetici bilgilerini doldur', style: TextStyle(fontSize: 12.5)),
          ),
        ]),
      ),
    );
  }
}
