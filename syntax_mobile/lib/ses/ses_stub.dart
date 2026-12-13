// Web dışı platformlar: ses özellikleri kapalı.

bool get sesTanimaDestekli => false;
bool get sesliOkumaDestekli => false;

void dinlemeyeBasla({required void Function(String metin) sonuc, required void Function() bitti}) => bitti();

void dinlemeyiDurdur() {}

void sesliOku(String metin) {}

void okumayiDurdur() {}
