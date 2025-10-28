from pysnmp.carrier.asyncio.dgram import udp
from pysnmp.carrier.asyncio.dispatch import AsyncioDispatcher
from pyasn1.codec.ber import encoder, decoder
from pysnmp.proto import api
import bisect
from app.utils import get_formatted_datetime


class MIB():
    def __init__(self, oid_str, cb):
        self.oid_str = oid_str
        self.name = tuple([int(x) for x in oid_str.split('.')])
        self.cb = cb

    def __eq__(self, other):
        return self.name == other

    def __ne__(self, other):
        return self.name != other

    def __lt__(self, other):
        return self.name < other

    def __le__(self, other):
        return self.name <= other

    def __gt__(self, other):
        return self.name > other

    def __ge__(self, other):
        return self.name >= other

    def __call__(self, *args):
        # return api.PROTOCOL_MODULES[protoVer].TimeTicks(
        #     (time.time() - self.birthday) * 100
        # )
        return self.cb(*args)

GET = 'GET'
GETNEXT = 'GETNEXT'
SET = 'SET'

class SnmpAPP():
    def __init__(self):
        self._transport_dispatcher = AsyncioDispatcher()
        self.community = ''
        self._mib_oids = []
        self._oid_map = {}
        self.mibInstance = {GET: [], GETNEXT: [], SET: []}
        self.mibInstrIdx = {GET: {}, GETNEXT: {}, SET: {}}

    def oid(self, oid_str, methods: list = [GET, GETNEXT]):
        def decorator(func):
            mib = MIB(oid_str, func)
            for method in methods:
                method_upper = method.upper()
                if method_upper not in self.mibInstance:
                    continue
                bisect.insort(self.mibInstance[method_upper], mib)  # 直接插入MIB对象
                self.mibInstrIdx[method_upper][oid_str] = mib
            # bisect.insort(self.mibInstance, mib)  # 直接插入MIB对象
            # self.mibInstrIdx[oid_str] = mib
            return func
        return decorator

    def _handle_request(self, transportDispatcher, transportDomain, transportAddress, wholeMsg):
        data_length = len(wholeMsg)
        while wholeMsg:
            msgVer = api.decodeMessageVersion(wholeMsg)
            if msgVer in api.PROTOCOL_MODULES:
                pMod = api.PROTOCOL_MODULES[msgVer]
            else:
                print("Unsupported SNMP version %s" % msgVer)
                return
            reqMsg, wholeMsg = decoder.decode(
                wholeMsg,
                asn1Spec=pMod.Message(),
            )

            # # 验证community字符串
            # community = pMod.apiMessage.get_community(reqMsg)
            # if community != self.community:
            #     print(f"Invalid community: {community}, expected: {self.community}")
            #     return
            rspMsg = pMod.apiMessage.get_response(reqMsg)
            rspPDU = pMod.apiMessage.get_pdu(rspMsg)
            reqPDU = pMod.apiMessage.get_pdu(reqMsg)
            print(f"SNMP request from {transportAddress[0]}:{transportAddress[1]}, length: {data_length} bytes, OID: {pMod.apiPDU.get_varbinds(reqPDU)[0][0]}")
            varBinds = []
            pendingErrors = []
            errorIndex = 0
            # GETNEXT PDU
            if reqPDU.isSameTypeWith(pMod.GetNextRequestPDU()):
                # Produce response var-binds
                for oid, val in pMod.apiPDU.get_varbinds(reqPDU):
                    errorIndex = errorIndex + 1
                    # Search next OID to report
                    nextIdx = bisect.bisect(self.mibInstance[GETNEXT], oid)
                    if nextIdx == len(self.mibInstance[GETNEXT]):
                        # Out of MIB
                        varBinds.append((oid, val))
                        pendingErrors.append((pMod.apiPDU.set_end_of_mib_error, errorIndex))
                    else:
                        # Report value if OID is found
                        response = self._get_response(self.mibInstance[GETNEXT][nextIdx](), msgVer)

                        varBinds.append((self.mibInstance[GETNEXT][nextIdx].name, response))
            # GET PDU
            elif reqPDU.isSameTypeWith(pMod.GetRequestPDU()):
                for oid, val in pMod.apiPDU.get_varbinds(reqPDU):
                    oid_str = '.'.join([str(x) for x in oid])
                    if oid_str in self.mibInstrIdx[GET]:
                        result = self.mibInstrIdx[GET][oid_str]() # 调用回调函数获取返回结果
                        response = self._get_response(result, msgVer) # 转换为SNMP响应类型
                        varBinds.append((oid, response))
                    else:
                        # No such instance
                        varBinds.append((oid, val))
                        pendingErrors.append(
                            (pMod.apiPDU.set_no_such_instance_error, errorIndex)
                        )
                        break
            # SET PDU
            elif reqPDU.isSameTypeWith(pMod.SetRequestPDU()):
                for oid, val in pMod.apiPDU.get_varbinds(reqPDU):
                    oid_str = '.'.join([str(x) for x in oid])
                    if oid_str in self.mibInstrIdx[SET]:
                        result = self.mibInstrIdx[SET][oid_str](val)
                        response = self._get_response(result, msgVer)
                        varBinds.append((oid, response))
                    else:
                        # No such instance
                        varBinds.append((oid, val))
                        pendingErrors.append(
                            (pMod.apiPDU.set_no_such_instance_error, errorIndex)
                        )
                        break
            else:
                # Report unsupported request type
                pMod.apiPDU.set_error_status(rspPDU, "genErr")
            pMod.apiPDU.set_varbinds(rspPDU, varBinds)
            # Commit possible error indices to response PDU
            for f, i in pendingErrors:
                f(rspPDU, i)
            transportDispatcher.send_message(
                encoder.encode(rspMsg), transportDomain, transportAddress
            )
        return wholeMsg

    def _get_response(self, res, msgVer):
        type_map = {
            'int': getattr(api.PROTOCOL_MODULES[msgVer], 'Integer' if msgVer == 0 else 'Integer32'),
            'str': api.PROTOCOL_MODULES[msgVer].OctetString,
            'float': lambda x: api.PROTOCOL_MODULES[msgVer].OctetString(str(x)),
            'bool': lambda x: api.PROTOCOL_MODULES[msgVer].Integer(1 if x else 0)
        }
        data_type = type(res).__name__
        if data_type in type_map:
            return type_map[data_type](res)
        elif data_type == tuple:
            if len(res) == 2 and isinstance(res[0], str):
                type_name, value = res
                # 使用字典映射而不是直接下标访问模块
                type_map = {
                    'Integer32': api.PROTOCOL_MODULES[msgVer].Integer32,
                    'OctetString': api.PROTOCOL_MODULES[msgVer].OctetString,
                    'Counter32': api.PROTOCOL_MODULES[msgVer].Counter32,
                    'Gauge32': api.PROTOCOL_MODULES[msgVer].Gauge32,
                    'Unsigned32': api.PROTOCOL_MODULES[msgVer].Unsigned32,
                    'TimeTicks': api.PROTOCOL_MODULES[msgVer].TimeTicks,
                }
                if type_name in type_map:
                    return type_map[type_name](value)

        # 其他类型默认转换为OctetString
        return api.PROTOCOL_MODULES[msgVer].OctetString(str(res))

    def run(self, host='localhost', port=161, community='public'):
        self.community = community
        # 配置UDP传输层
        try:
            self._transport_dispatcher.register_transport(
                udp.DOMAIN_NAME,
                udp.UdpAsyncioTransport().open_server_mode((host, port))
            )
            # 注册回调函数
            self._transport_dispatcher.register_recv_callback(self._handle_request)
            # 启动事件循环
            self._transport_dispatcher.job_started(1)

            print(f'{get_formatted_datetime()} SNMP agent listening on UDP {host}:{port} [SNMPv2c, community "{self.community}"] (CTRL + C to quit)')
            self._transport_dispatcher.run_dispatcher()
        except KeyboardInterrupt:
            print(f'{get_formatted_datetime()} SNMP agent stopped')
            self._transport_dispatcher.close_dispatcher()

    # 以线程方式运行SNMP应用
    def run_with_thread(self, host='localhost', port=161, community='public'):
        import asyncio
        # 创建新的事件循环
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            # 配置SNMP应用使用新事件循环
            self._transport_dispatcher.loop = loop
            self.run(host, port, community)
            # 运行事件循环
            loop.run_forever()
        except Exception as e:
            print(f"[SNMP] Error: {e}")
        finally:
            if not loop.is_closed():
                loop.close()
            print('[SNMP] Event loop closed')

    def stop(self):
        self._transport_dispatcher.close_dispatcher()
        self._transport_dispatcher.job_finished(1)
        print('[SNMP] Dispatcher stopped')
