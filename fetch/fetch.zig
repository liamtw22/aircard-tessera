//! Small HTTPS downloader and signature checker for the AirCard: its own OpenSSL (1.0.0) is too old for today's servers.
//!   fetch get URL FILE MAXBYTES CA.pem     follows redirects, checks the server's certificate
//!   fetch verify KEY FILE SIGNATURE        KEY = 32 bytes, SIGNATURE = file with 64 bytes, both base64 (ed25519)
//! Linux 3.0 has no getrandom, so random numbers come from /dev/urandom.
const std = @import("std");
const c = struct {
    extern "c" fn fopen([*:0]const u8, [*:0]const u8) ?*anyopaque;
    extern "c" fn fread([*]u8, usize, usize, *anyopaque) usize;
    extern "c" fn fwrite([*]const u8, usize, usize, *anyopaque) usize;
    extern "c" fn fflush(*anyopaque) c_int;
    extern "c" fn fclose(*anyopaque) c_int;
    extern "c" fn alarm(c_uint) c_uint;
};
const gpa = std.heap.c_allocator;
/// musl's plain `time` answers with 32 bits on 32-bit systems.
const time = @extern(*const fn (?*anyopaque) callconv(.c) i64, .{ .name = if (@sizeOf(usize) == 4) "__time64" else "time" });

fn urandom(_: ?*anyopaque, buffer: []u8) std.Io.RandomSecureError!void {
    const f = c.fopen("/dev/urandom", "rb") orelse return error.EntropyUnavailable;
    defer _ = c.fclose(f);
    if (c.fread(buffer.ptr, 1, buffer.len, f) != buffer.len) return error.EntropyUnavailable;
}
fn random(_: ?*anyopaque, buffer: []u8) void {
    urandom(null, buffer) catch std.process.exit(4);
}
fn slurp(path: [*:0]const u8, max: usize) ![]u8 {
    const f = c.fopen(path, "rb") orelse return error.CannotOpen;
    defer _ = c.fclose(f);
    const b = try gpa.alloc(u8, max + 1);
    const n = c.fread(b.ptr, 1, b.len, f);
    return if (n > max) error.TooLarge else b[0..n];
}
fn unbase64(out: []u8, text: []const u8) !void {
    const t = std.mem.trim(u8, text, " \r\n\t");
    const d = std.base64.standard.Decoder;
    if (try d.calcSizeForSlice(t) != out.len) return error.WrongLength;
    try d.decode(out, t);
}

/// Writes to a file up to a limit, so a wrong answer cannot fill the storage. What comes after that is thrown away, up to
/// 2 MB, so that an error page that is too long still ends with the server's status and not with a failed write.
const Out = struct {
    file: *anyopaque,
    left: usize,
    spare: usize = 2 << 20,
    over: bool = false,
    w: std.Io.Writer,
    fn drain(w: *std.Io.Writer, data: []const []const u8, splat: usize) std.Io.Writer.Error!usize {
        const o: *Out = @alignCast(@fieldParentPtr("w", w));
        try o.put(w.buffered());
        w.end = 0;
        var n: usize = 0;
        for (data[0 .. data.len - 1]) |d| {
            try o.put(d);
            n += d.len;
        }
        for (0..splat) |_| {
            try o.put(data[data.len - 1]);
            n += data[data.len - 1].len;
        }
        return n;
    }
    fn put(o: *Out, d: []const u8) std.Io.Writer.Error!void {
        if (d.len > o.left) {
            if (d.len > o.spare) return error.WriteFailed;
            o.spare -= d.len;
            o.left = 0;
            o.over = true;
            return;
        }
        o.left -= d.len;
        if (c.fwrite(d.ptr, 1, d.len, o.file) != d.len or c.fflush(o.file) != 0) return error.WriteFailed;
    }
};

fn get(url: []const u8, path: [*:0]const u8, max: usize, ca: [*:0]const u8) !void {
    _ = c.alarm(900);
    var threaded: std.Io.Threaded = .init(gpa, .{});
    var io = threaded.io();
    var table = io.vtable.*;
    table.randomSecure = urandom;
    table.random = random;
    io.vtable = &table;
    const now = time(null);
    var client: std.http.Client = .{ .allocator = gpa, .io = io, .now = .{ .nanoseconds = @as(i96, now) * std.time.ns_per_s } };
    const pem = try slurp(ca, 1 << 20);
    var rest: []const u8 = pem;
    const begin = "-----BEGIN CERTIFICATE-----";
    const decoder = std.base64.standard.decoderWithIgnore(" \r\n\t");
    while (std.mem.indexOf(u8, rest, begin)) |at| {
        rest = rest[at + begin.len ..];
        const end = std.mem.indexOf(u8, rest, "-----END") orelse break;
        const start: u32 = @intCast(client.ca_bundle.bytes.items.len);
        const room = try client.ca_bundle.bytes.addManyAsSlice(gpa, decoder.calcSizeUpperBound(end));
        const n = try decoder.decode(room, rest[0..end]);
        client.ca_bundle.bytes.items.len = start + n;
        client.ca_bundle.parseCert(gpa, start, now) catch {
            client.ca_bundle.bytes.items.len = start;
        };
    }
    gpa.free(pem);
    if (client.ca_bundle.map.count() == 0) return error.NoUsableCertificatesOrWrongDate;
    const f = c.fopen(path, "wb") orelse return error.CannotCreate;
    var buffer: [16384]u8 = undefined;
    var out: Out = .{ .file = f, .left = max, .w = .{ .buffer = &buffer, .vtable = &.{ .drain = Out.drain } } };
    const r = try client.fetch(.{ .location = .{ .url = url }, .response_writer = &out.w, .keep_alive = false, .redirect_behavior = @enumFromInt(6), .headers = .{ .accept_encoding = .{ .override = "identity" }, .user_agent = .{ .override = "aircard" } } });
    try out.w.flush();
    if (c.fclose(f) != 0) return error.WriteFailed;
    if (r.status != .ok) {
        std.debug.print("the server answered {d}\n", .{@intFromEnum(r.status)});
        std.process.exit(3);
    }
    if (out.over) return error.TooLarge;
}

fn verify(key: []const u8, path: [*:0]const u8, sig: [*:0]const u8) !void {
    const Ed = std.crypto.sign.Ed25519;
    var k: [32]u8 = undefined;
    var s: [64]u8 = undefined;
    try unbase64(&k, key);
    try unbase64(&s, try slurp(sig, 4096));
    try Ed.Signature.fromBytes(s).verify(try slurp(path, 1 << 20), try Ed.PublicKey.fromBytes(k));
}

pub fn main(init: std.process.Init.Minimal) u8 {
    var args = init.args.iterate();
    var a: [6][:0]const u8 = undefined;
    var n: usize = 0;
    while (args.next()) |v| : (n += 1) {
        if (n == a.len) return 2;
        a[n] = v;
    }
    if (n == 6 and std.mem.eql(u8, a[1], "get")) {
        const max = std.fmt.parseInt(usize, a[4], 10) catch return 2;
        get(a[2], a[3], max, a[5]) catch |e| return fail(e);
    } else if (n == 5 and std.mem.eql(u8, a[1], "verify")) {
        verify(a[2], a[3], a[4]) catch |e| return fail(e);
    } else return 2;
    return 0;
}
fn fail(e: anyerror) u8 {
    std.debug.print("{s}\n", .{@errorName(e)});
    return 1;
}
