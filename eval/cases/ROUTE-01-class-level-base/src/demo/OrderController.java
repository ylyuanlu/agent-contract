package demo;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 没有类级映射的控制器：方法级 @RequestMapping 不能被当成类级基址。
 *
 * 取"文件里第一个 @RequestMapping"会把这里的 "/order/{id}" 当成基址，
 * 于是 /detail 变成 "/order/{id}/detail"——后端真实路径里没有这一段。
 */
@RestController
public class OrderController {

    @RequestMapping("/order/{id}")
    public Object one() {
        return null;
    }

    @GetMapping("/detail")
    public Object detail() {
        return null;
    }
}
