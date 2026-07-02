// Notifications Screen
import 'package:flutter/material.dart';
import '../../services/api_service.dart';

class NotificationsScreen extends StatefulWidget {
  const NotificationsScreen({super.key});
  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  List<dynamic> _items = [];
  int _unread = 0;
  bool _loading = true;

  @override
  void initState() { super.initState(); _load(); }

  Future<void> _load() async {
    try {
      final data = await ApiService().getNotifications();
      if (mounted) setState(() {
        _items = data['items'] as List? ?? [];
        _unread = data['unread_count'] as int? ?? 0;
        _loading = false;
      });
    } catch (_) { if (mounted) setState(() => _loading = false); }
  }

  Future<void> _markRead(String id, int index) async {
    try {
      await ApiService().markNotificationRead(id);
      if (mounted) setState(() { (_items[index] as Map)['is_read'] = true; _unread = (_unread - 1).clamp(0, 999); });
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text('Notifications${_unread > 0 ? " ($_unread)" : ""}'),
        actions: [
          if (_unread > 0)
            TextButton(
              onPressed: () async {
                for (int i = 0; i < _items.length; i++) {
                  final m = _items[i] as Map;
                  if (!(m['is_read'] as bool? ?? false)) {
                    await ApiService().markNotificationRead(m['id'] as String);
                  }
                }
                await _load();
              },
              child: const Text('Mark all read'),
            ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _items.isEmpty
              ? const Center(child: Text('No notifications'))
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView.separated(
                    padding: const EdgeInsets.all(16),
                    itemCount: _items.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (ctx, i) {
                      final n = _items[i] as Map<String, dynamic>;
                      final isRead = n['is_read'] as bool? ?? false;
                      final cat = n['category'] as String? ?? '';
                      final catIcon = cat == 'security' ? '🔐' : cat == 'otp' ? '📱' : 'ℹ️';
                      return Card(
                        color: isRead ? null : Colors.blue.withOpacity(0.04),
                        child: ListTile(
                          contentPadding: const EdgeInsets.all(14),
                          leading: Text(catIcon, style: const TextStyle(fontSize: 24)),
                          title: Text(n['title'] as String? ?? '', style: TextStyle(fontWeight: isRead ? FontWeight.normal : FontWeight.bold, fontSize: 14)),
                          subtitle: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(n['body'] as String? ?? '', style: const TextStyle(fontSize: 12, height: 1.4)),
                              const SizedBox(height: 4),
                              Text(n['created_at'] as String? ?? '', style: const TextStyle(fontSize: 11, color: Colors.grey)),
                            ],
                          ),
                          onTap: isRead ? null : () => _markRead(n['id'] as String, i),
                        ),
                      );
                    },
                  ),
                ),
    );
  }
}
