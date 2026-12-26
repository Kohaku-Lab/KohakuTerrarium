# Runs in the container of build.py: the programs of one ABI, from /sources to /out.
# build.sh <aarch64|x86_64>
set -e
arch=$1
target=$arch-alpine-linux-musl
root=/root-$arch
work=/work
jobs=$(nproc); [ "$jobs" -gt 12 ] && jobs=12
pages="-Wl,-z,max-page-size=16384"

# The packages are signed, so any mirror will do.
packages="build-base clang lld llvm make perl python3 patch bash bison autoconf automake cmake file linux-headers"
for mirror in cdn.alpinelinux.org mirrors.edge.kernel.org/alpine mirror.leaseweb.com/alpine none; do
    [ $mirror != none ] || { echo "Alpine Linux: no mirror gives its packages"; exit 1; }
    sed -i "s|//.*/v|//$mirror/v|" /etc/apk/repositories
    apk add -q $packages && break
    sleep 20
done
mkdir -p $work $root/etc/apk
cp -r /etc/apk/keys /etc/apk/repositories $root/etc/apk/
# The scripts of a foreign architecture cannot run here, and are not needed.
apk add -q --root $root --arch $arch --initdb --no-scripts --allow-untrusted \
    musl-dev gcc linux-headers || true
rm -f $root/usr/bin/*ld* $root/usr/$target/bin/*

export LD=ld.lld AR=llvm-ar RANLIB=llvm-ranlib STRIP=llvm-strip
export CC="clang --target=$target --sysroot=$root --ld-path=/usr/bin/ld.lld -Wno-unused-command-line-argument"

# make, and only its errors when it fails
quietly() {
    log=$1; shift
    "$@" >$work/$log.log 2>&1 || { grep -E "error|undefined|unable" $work/$log.log | head -20; tail -20 $work/$log.log; exit 1; }
}

unpack() {
    cd $work
    tar xf /sources/$1.tar.*
    cd $1-*/
}

# The loader, and the same libc for the programs that follow.
unpack musl
cp -r /programs/libc/android src/
cp /programs/libc/internal/android_app.h src/internal/
python3 /programs/libc/apply.py . $arch
libgcc=$(ls $root/usr/lib/gcc/$target/*/libgcc.a | head -1)
quietly musl.configure ./configure --target=$arch LIBCC=$libgcc CFLAGS="-Os" LDFLAGS="$pages" --prefix=/ --disable-gcc-wrapper
quietly musl make -j$jobs lib/libc.so lib/libc.a lib/crt1.o lib/rcrt1.o lib/Scrt1.o lib/crti.o lib/crtn.o
llvm-strip --strip-unneeded -o /out/libktmusl.so lib/libc.so
cp lib/libc.a lib/*crt*.o $root/usr/lib/

unpack bash
export LDFLAGS="-static-pie $pages" CFLAGS="-Os -fPIE -std=gnu17 -Wno-everything"
export CC_FOR_BUILD="gcc -std=gnu17" CFLAGS_FOR_BUILD="-std=gnu17 -g"
export bash_cv_getcwd_malloc=yes bash_cv_func_sigsetjmp=present
quietly bash.configure ./configure --host=$target --build=x86_64-alpine-linux-musl \
    --without-bash-malloc --disable-nls --enable-static-link
quietly bash make -j$jobs CC_FOR_BUILD="$CC_FOR_BUILD"
llvm-strip -o /out/libbash.so bash
unset LDFLAGS CFLAGS CC_FOR_BUILD CFLAGS_FOR_BUILD

# For git over https. Mbed TLS may be used under the GPL, as git is.
unpack zlib
CFLAGS="-Os -fPIE" quietly zlib.configure ./configure --static --prefix=/usr
quietly zlib make -j$jobs libz.a
cp libz.a $root/usr/lib/; cp zlib.h zconf.h $root/usr/include/

unpack mbedtls
quietly mbedtls.configure cmake -S . -B out -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=$arch \
    -DCMAKE_C_COMPILER=clang -DCMAKE_C_COMPILER_TARGET=$target -DCMAKE_SYSROOT=$root \
    -DCMAKE_EXE_LINKER_FLAGS=--ld-path=/usr/bin/ld.lld -DCMAKE_C_FLAGS="-Os -fPIE" -DCMAKE_BUILD_TYPE=None \
    -DCMAKE_INSTALL_PREFIX=/usr -DCMAKE_INSTALL_LIBDIR=lib -DENABLE_PROGRAMS=OFF -DENABLE_TESTING=OFF
quietly mbedtls cmake --build out -j$jobs
DESTDIR=$root quietly mbedtls.install cmake --install out

unpack curl
CFLAGS="-Os -fPIE" quietly curl.configure ./configure --host=$target --build=x86_64-alpine-linux-musl \
    --prefix=/usr --disable-shared --enable-static --with-mbedtls=$root/usr --without-openssl --with-zlib \
    --without-libpsl --without-brotli --without-zstd --without-nghttp2 --without-libidn2 \
    --disable-ares --disable-ldap --disable-docs --disable-manual --disable-ftp --disable-file \
    --disable-dict --disable-telnet --disable-tftp --disable-pop3 --disable-imap --disable-smtp \
    --disable-gopher --disable-mqtt --disable-rtsp --disable-smb --disable-ipfs --disable-ntlm \
    --disable-unix-sockets --without-ca-bundle --without-ca-path
quietly curl make -j$jobs -C lib
quietly curl.install make -C lib install DESTDIR=$root
quietly curl.headers make -C include install DESTDIR=$root

unpack git
quietly git make -j$jobs NO_PERL=1 NO_PYTHON=1 NO_TCLTK=1 NO_GETTEXT=1 NO_EXPAT=1 NO_RUST=1 NO_OPENSSL=1 \
    NO_REGEX=NeedsStartEnd NO_INSTALL_HARDLINKS=1 INSTALL_SYMLINKS=1 RUNTIME_PREFIX=YesPlease \
    SHELL_PATH=/bin/sh HOST_CPU=$arch uname_M=$arch uname_S=Linux prefix=/usr CURL_CONFIG=true \
    CC="$CC" AR=llvm-ar CFLAGS="-Os -fPIE -DCURL_STATICLIB" LDFLAGS="-static-pie $pages" \
    CURL_LDFLAGS="-Wl,--start-group -lcurl -lmbedtls -lmbedx509 -lmbedcrypto -lz -Wl,--end-group" \
    git git-remote-http
llvm-strip -o /out/libgit.so git
llvm-strip -o /out/libgitremote.so git-remote-http

ls -l /out
file -b /out/*.so | cut -c1-120
