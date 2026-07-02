// Sessions Screen
import 'package:flutter/material.dart';
import '../../services/api_service.dart';

class SessionsScreen extends StatefulWidget {
  const SessionsScreen({super.key});
  @override
  State<SessionsScreen> createState() => _SessionsScreenState();
}

class _SessionsScreenState extends State<SessionsScreen> {
  List<dynamic> _sessions = [];
  bool _loading = true;

  @override
  void initState() { super.initState(); _load(); }

  Future<void> _load() async {
    try {
      final sessions = await ApiService().getSessions();
      if (mounted) setState(() { _sessions = sessions; _loading = false; });
    } catch (_) { if (mounted) setState(() => _loading = false); }
  }

  Future<void> _revoke(String id, int index) async {
    try {
      await ApiService().revokeSession(id);
      if (mounted) setState(() => _sessions.removeAt(index));
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Session revoked.')));
    } catch (_) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Failed to revoke session.')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Active Sessions')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView.separated(
                padding: const EdgeInsets.all(16),
                itemCount: _sessions.length,
                separatorBuilder: (_, __) => const SizedBox(height: 8),
                itemBuilder: (ctx, i) {
                  final s = _sessions[i] as Map<String, dynamic>;
                  return Card(
                    child: ListTile(
                      contentPadding: const EdgeInsets.all(14),
                      leading: Container(
                        width: 40, height: 40,
                        decoration: BoxDecoration(color: Colors.blue.withOpacity(0.1), borderRadius: BorderRadius.circular(10)),
                        child: const Icon(Icons.computer, color: Colors.blue, size: 20),
                      ),
                      title: Text(
                        i == 0 ? 'Current Session' : (s['user_agent'] ?? 'Unknown').toString().split(' ').first,
                        style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
                      ),
                      subtitle: Text('IP: ${s['ip_address'] ?? 'Unknown'}', style: const TextStyle(fontSize: 12)),
                      trailing: i == 0
                          ? Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                              decoration: BoxDecoration(color: Colors.green.withOpacity(0.1), borderRadius: BorderRadius.circular(20)),
                              child: const Text('Current', style: TextStyle(color: Colors.green, fontSize: 11, fontWeight: FontWeight.bold)),
                            )
                          : IconButton(
                              icon: const Icon(Icons.close, color: Colors.red, size: 20),
                              onPressed: () => _revoke(s['id'] as String, i),
                            ),
                    ),
                  );
                },
              ),
            ),
    );
  }
}
