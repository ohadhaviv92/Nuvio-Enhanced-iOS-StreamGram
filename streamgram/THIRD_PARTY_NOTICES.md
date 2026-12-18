# StreamGram embedded components

Nuvio Enhanced and this fork: GPL-3.0, see the repository LICENSE.

StreamGram 1.2.0, commit 2f0a7cfa90fdd995e0412e517045ab0f45e0321f:
https://github.com/ohadhaviv92/streamgram — GPL-3.0.
Its license is bundled as server/LICENSE. Its complete corresponding source is
available at https://github.com/ohadhaviv92/streamgram/tree/2f0a7cfa90fdd995e0412e517045ab0f45e0321f.

Node.js mobile 24.20.0-0, commit 9011fa4364d33b6f5e05d1408051b7e08ffb8dae:
https://github.com/digidem/nodejs-mobile — MIT and bundled component licenses,
included in full as NODE_LICENSE.

CommonCrypto N-API bridge and cifrante adapter adapted from NuvioTVOS,
commit b061c9d0fabad6814152beee7b78357ef6e8ff35:
https://github.com/david325345/NuvioTVOS/tree/b061c9d0fabad6814152beee7b78357ef6e8ff35/tvosApp/NuvioTV/NodeCrypto
and AIOInstaller/streamgram-shims/cifrante-addon — GPL-3.0.
The bridge uses Apple's system CommonCrypto framework.

StreamGram's JavaScript dependency licenses/notices remain in server/node_modules.
dependencies.json records the exact packaged names, versions and declared licenses.
teleproto is MIT; cifrante is MIT. The build rejects dynamic native addons.
The portable archive omits standalone license files for consola 2.15.3 and
tr46 0.0.3. Supplemental MIT texts are bundled under licenses/, obtained from
their upstream repositories:
https://github.com/unjs/consola/blob/3190635d437f3bb83269b1ec858565ffe44c42a3/LICENSE
and https://github.com/jsdom/tr46/blob/feff5a1db5fbae23242c15efa4e64f71c9750af0/LICENSE.md.
cookie-signature, imurmurhash and isarray include MIT notices in their READMEs.
Redistribution must retain these notices, the complete license texts and access
to the corresponding fork source, including modifications and build scripts.
